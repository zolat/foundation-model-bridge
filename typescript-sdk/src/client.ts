import { spawn, type ChildProcessWithoutNullStreams } from "node:child_process";
import { createInterface, type Interface } from "node:readline";

import {
  AFMBError,
  BridgeStartupError,
  errorFromPayload,
  RequestTimeoutError
} from "./errors";
import { parseStructuredOutput, schemaToJSONSchema } from "./schema";
import type {
  GenerateOptions,
  GenerateResult,
  JSONSchema,
  StreamEvent,
  StructuredGenerateOptions,
  StructuredGenerateResult
} from "./types";
import type { ZodTypeAny } from "zod";

type PendingRequest = {
  resolve: (value: Record<string, unknown>) => void;
  reject: (reason: unknown) => void;
  streamQueue?: StreamQueue;
};

type StreamQueue = {
  items: StreamEvent[];
  resolvers: Array<(event: StreamEvent) => void>;
};

export type AFMBClientOptions = {
  workerCmd?: string[];
  timeoutMs?: number;
  debug?: boolean;
};

export class AFMBClient {
  private readonly workerCmd: string[];
  private readonly timeoutMs: number;
  private readonly debug: boolean;

  private process?: ChildProcessWithoutNullStreams;
  private rl?: Interface;
  private pending = new Map<string, PendingRequest>();
  private requestCounter = 0;

  constructor(options: AFMBClientOptions = {}) {
    this.workerCmd = options.workerCmd ?? [process.env.AFMB_WORKER_PATH ?? "afmb-worker"];
    this.timeoutMs = options.timeoutMs ?? 120_000;
    this.debug = options.debug ?? process.env.AFMB_DEBUG === "1";
  }

  async start(): Promise<void> {
    if (this.process) {
      return;
    }

    const [command, ...args] = this.workerCmd;
    this.process = spawn(command, args, { stdio: ["pipe", "pipe", "pipe"] });
    if (!this.process.stdout || !this.process.stdin) {
      throw new BridgeStartupError("BRIDGE_STARTUP", "Failed to attach to worker stdio");
    }

    this.rl = createInterface({ input: this.process.stdout });
    this.rl.on("line", (line) => {
      void this.handleLine(line);
    });

    this.process.stderr.on("data", (chunk) => {
      if (this.debug) {
        process.stderr.write(`[afmb-worker] ${chunk.toString()}`);
      }
    });

    try {
      await this.initialize();
    } catch (error) {
      await this.forceTerminate();
      throw error;
    }
  }

  async close(): Promise<void> {
    if (!this.process) {
      return;
    }

    try {
      await this.shutdown();
    } catch {
      // ignore shutdown errors during close
    }

    this.rl?.close();
    if (!this.process.killed) {
      this.process.kill("SIGTERM");
    }

    this.process = undefined;
    this.rl = undefined;
    this.pending.clear();
  }

  async initialize(): Promise<Record<string, unknown>> {
    return this.request("initialize", {});
  }

  async listModels(): Promise<Array<Record<string, unknown>>> {
    const result = await this.request("list_models", {});
    return Array.isArray(result.models) ? (result.models as Array<Record<string, unknown>>) : [];
  }

  async generate(options: GenerateOptions): Promise<GenerateResult> {
    const result = await this.request("generate", options);
    return parseGenerateResult(result);
  }

  async generateStructured<T>(
    options: StructuredGenerateOptions<ZodTypeAny | JSONSchema>
  ): Promise<StructuredGenerateResult<T>> {
    const { schema, ...rest } = options;
    const jsonSchema = schemaToJSONSchema(schema);
    const result = await this.request("generate_structured", {
      ...rest,
      schema: jsonSchema
    });

    const payload = result.object;
    if (!isObject(payload)) {
      throw new AFMBError("PROTOCOL_ERROR", "Structured result.object must be an object");
    }

    return {
      object: parseStructuredOutput<T>(payload, schema),
      model: String(result.model ?? ""),
      usage: parseUsage(result.usage),
      tags: isObject(result.tags) ? result.tags : undefined
    };
  }

  async *streamGenerate(options: GenerateOptions): AsyncGenerator<StreamEvent, void, unknown> {
    yield* this.streamRequest("stream_generate", options);
  }

  async *streamGenerateStructured(
    options: StructuredGenerateOptions<ZodTypeAny | JSONSchema>
  ): AsyncGenerator<StreamEvent, void, unknown> {
    const { schema, ...rest } = options;
    yield* this.streamRequest("stream_generate_structured", {
      ...rest,
      schema: schemaToJSONSchema(schema)
    });
  }

  async shutdown(): Promise<void> {
    await this.request("shutdown", {});
  }

  private async request(
    method: string,
    params: Record<string, unknown>
  ): Promise<Record<string, unknown>> {
    await this.start();
    const { requestId, responsePromise } = this.sendRequest(method, params);
    try {
      return await this.withTimeout(responsePromise);
    } finally {
      this.pending.delete(requestId);
    }
  }

  private async *streamRequest(
    method: string,
    params: Record<string, unknown>
  ): AsyncGenerator<StreamEvent, void, unknown> {
    await this.start();
    const queue: StreamQueue = { items: [], resolvers: [] };
    const { requestId, responsePromise } = this.sendRequest(method, params, queue);
    let responseSettled = false;
    responsePromise.finally(() => {
      responseSettled = true;
    });

    try {
      while (true) {
        if (responseSettled && queue.items.length === 0) {
          break;
        }

        const event = await this.withTimeout(this.readQueue(queue));
        yield event;
        if (event.type === "done" || event.type === "error") {
          break;
        }
      }

      await this.withTimeout(responsePromise);
    } finally {
      this.pending.delete(requestId);
    }
  }

  private sendRequest(
    method: string,
    params: Record<string, unknown>,
    streamQueue?: StreamQueue
  ): { requestId: string; responsePromise: Promise<Record<string, unknown>> } {
    if (!this.process || !this.process.stdin) {
      throw new BridgeStartupError("BRIDGE_STARTUP", "Client is not started");
    }

    this.requestCounter += 1;
    const requestId = `req_${this.requestCounter}`;

    const responsePromise = new Promise<Record<string, unknown>>((resolve, reject) => {
      this.pending.set(requestId, { resolve, reject, streamQueue });
    });

    const frame = {
      jsonrpc: "2.0",
      id: requestId,
      method,
      params: compact(params)
    };

    const raw = `${JSON.stringify(frame)}\n`;
    if (this.debug) {
      process.stderr.write(`-> ${raw}`);
    }
    this.process.stdin.write(raw);

    return { requestId, responsePromise };
  }

  private async handleLine(line: string): Promise<void> {
    if (this.debug) {
      process.stderr.write(`<-${line}\n`);
    }

    let message: unknown;
    try {
      message = JSON.parse(line);
    } catch {
      return;
    }

    if (!isObject(message)) {
      return;
    }

    if (message.method === "stream_event" && isObject(message.params)) {
      const requestId = message.params.request_id;
      const event = message.params.event;
      if (typeof requestId !== "string" || !isObject(event) || typeof event.type !== "string") {
        return;
      }
      const pending = this.pending.get(requestId);
      if (!pending?.streamQueue) {
        return;
      }
      this.pushQueue(pending.streamQueue, {
        type: event.type as StreamEvent["type"],
        payload: isObject(event.payload) ? event.payload : null
      });
      return;
    }

    const requestId = message.id;
    if (typeof requestId !== "string") {
      return;
    }
    const pending = this.pending.get(requestId);
    if (!pending) {
      return;
    }

    if (isObject(message.error)) {
      pending.reject(errorFromPayload(message.error));
      if (pending.streamQueue) {
        this.pushQueue(pending.streamQueue, {
          type: "error",
          payload: { error: message.error }
        });
      }
      return;
    }

    const result = isObject(message.result) ? message.result : {};
    pending.resolve(result);
  }

  private pushQueue(queue: StreamQueue, event: StreamEvent): void {
    const resolver = queue.resolvers.shift();
    if (resolver) {
      resolver(event);
      return;
    }
    queue.items.push(event);
  }

  private readQueue(queue: StreamQueue): Promise<StreamEvent> {
    const item = queue.items.shift();
    if (item) {
      return Promise.resolve(item);
    }
    return new Promise<StreamEvent>((resolve) => {
      queue.resolvers.push(resolve);
    });
  }

  private async withTimeout<T>(promise: Promise<T>): Promise<T> {
    let timeout: NodeJS.Timeout | undefined;
    const timeoutPromise = new Promise<never>((_, reject) => {
      timeout = setTimeout(() => {
        reject(new RequestTimeoutError("TIMEOUT", "Request timed out", true));
      }, this.timeoutMs);
    });

    try {
      return await Promise.race([promise, timeoutPromise]);
    } finally {
      if (timeout) {
        clearTimeout(timeout);
      }
    }
  }

  private async forceTerminate(): Promise<void> {
    this.rl?.close();
    if (this.process && !this.process.killed) {
      this.process.kill("SIGTERM");
    }
    this.process = undefined;
    this.rl = undefined;
    this.pending.clear();
  }
}

function parseGenerateResult(value: Record<string, unknown>): GenerateResult {
  return {
    text: String(value.text ?? ""),
    model: String(value.model ?? ""),
    usage: parseUsage(value.usage),
    tags: isObject(value.tags) ? value.tags : undefined
  };
}

function parseUsage(value: unknown): GenerateResult["usage"] {
  if (!isObject(value)) {
    return { prompt_tokens: 0, completion_tokens: 0 };
  }
  return {
    prompt_tokens: Number(value.prompt_tokens ?? 0),
    completion_tokens: Number(value.completion_tokens ?? 0)
  };
}

function compact(value: Record<string, unknown>): Record<string, unknown> {
  return Object.fromEntries(Object.entries(value).filter(([, v]) => v !== undefined));
}

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
