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
  ChatCompletion,
  ChatCompletionChunk,
  ChatCompletionsCreateParams,
  CompatMode,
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
  defaultModel?: string;
  defaultCompatMode?: CompatMode;
  queueEnabled?: boolean;
  maxConcurrentRequests?: number;
  maxQueueSize?: number;
  queueTimeoutMs?: number;
};

const BASIC_COMPLETION_SCHEMA: JSONSchema = {
  type: "object",
  properties: {
    output: {
      type: "string",
      description: "Generated output goes here."
    }
  },
  required: ["output"]
};

export class AFMBClient {
  private readonly workerCmd: string[];
  private readonly timeoutMs: number;
  private readonly debug: boolean;
  private readonly defaultModel?: string;
  private readonly defaultCompatMode: CompatMode;
  private readonly queueEnabled: boolean;
  private readonly maxConcurrentRequests: number;
  private readonly maxQueueSize: number;
  private readonly queueTimeoutMs?: number;

  private process?: ChildProcessWithoutNullStreams;
  private rl?: Interface;
  private pending = new Map<string, PendingRequest>();
  private requestCounter = 0;
  private queueRunning = 0;
  private queueWaiting = 0;
  private queueWaiters: Array<{
    resolve: (release: () => void) => void;
    reject: (error: AFMBError) => void;
    timer?: NodeJS.Timeout;
  }> = [];

  readonly chat = {
    completions: {
      create: (
        params: ChatCompletionsCreateParams
      ): Promise<ChatCompletion> | AsyncGenerator<ChatCompletionChunk> =>
        this.createChatCompletion(params),
      stream: (params: Omit<ChatCompletionsCreateParams, "stream">): AsyncGenerator<ChatCompletionChunk> =>
        this.streamChatCompletion({ ...params, stream: true })
    }
  };

  constructor(options: AFMBClientOptions = {}) {
    this.workerCmd = options.workerCmd ?? [process.env.AFMB_WORKER_PATH ?? "afmb-worker"];
    this.timeoutMs = options.timeoutMs ?? 120_000;
    this.debug = options.debug ?? process.env.AFMB_DEBUG === "1";
    this.defaultModel = options.defaultModel;
    this.defaultCompatMode = options.defaultCompatMode ?? "basic";
    this.queueEnabled = options.queueEnabled ?? true;
    this.maxConcurrentRequests = Math.max(1, options.maxConcurrentRequests ?? 1);
    this.maxQueueSize = Math.max(1, options.maxQueueSize ?? 100);
    this.queueTimeoutMs = options.queueTimeoutMs;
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
    this.rejectQueueWaiters("INTERNAL_ERROR", "Client closed while waiting for queue slot");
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

  createChatCompletion(
    params: ChatCompletionsCreateParams
  ): Promise<ChatCompletion> | AsyncGenerator<ChatCompletionChunk> {
    if (params.stream) {
      return this.streamChatCompletion(params);
    }
    return this.createNonStreamingChatCompletion(params);
  }

  async *streamChatCompletion(
    params: ChatCompletionsCreateParams
  ): AsyncGenerator<ChatCompletionChunk, void, unknown> {
    const parsed = parseMessages(params.messages);
    if (!parsed.prompt) {
      throw new AFMBError("INVALID_REQUEST", "messages must include textual user/assistant content");
    }

    const mode = params.afmb_mode ?? this.defaultCompatMode;
    const model = params.model ?? this.defaultModel ?? "apple.foundation-models.default";
    const tags = buildCompatTags(mode, params.tags);

    const completionId = `chatcmpl_${randomId()}`;
    const created = Math.floor(Date.now() / 1000);

    yield {
      id: completionId,
      object: "chat.completion.chunk",
      created,
      model,
      choices: [{ index: 0, delta: { role: "assistant" }, finish_reason: null }]
    };

    if (mode === "basic") {
      let lastOutput = "";
      const stream = this.streamGenerateStructured({
        prompt: parsed.prompt,
        system: parsed.system,
        model: params.model ?? this.defaultModel,
        temperature: params.temperature,
        max_tokens: params.max_tokens,
        tags,
        schema: BASIC_COMPLETION_SCHEMA
      });

      for await (const event of stream) {
        if (event.type === "partial_structured" && isObject(event.payload)) {
          const current = String(event.payload.output ?? "");
          if (!current) {
            continue;
          }
          const delta = current.startsWith(lastOutput) ? current.slice(lastOutput.length) : current;
          lastOutput = current;
          if (!delta) {
            continue;
          }
          yield {
            id: completionId,
            object: "chat.completion.chunk",
            created,
            model,
            choices: [{ index: 0, delta: { content: delta }, finish_reason: null }]
          };
        }
        if (event.type === "done") {
          break;
        }
      }
    } else {
      const stream = this.streamGenerate({
        prompt: parsed.prompt,
        system: parsed.system,
        model: params.model ?? this.defaultModel,
        temperature: params.temperature,
        max_tokens: params.max_tokens,
        tags
      });
      for await (const event of stream) {
        if (event.type === "token" && isObject(event.payload)) {
          const text = String(event.payload.text ?? "");
          if (!text) {
            continue;
          }
          yield {
            id: completionId,
            object: "chat.completion.chunk",
            created,
            model,
            choices: [{ index: 0, delta: { content: text }, finish_reason: null }]
          };
        }
        if (event.type === "done") {
          break;
        }
      }
    }

    yield {
      id: completionId,
      object: "chat.completion.chunk",
      created,
      model,
      choices: [{ index: 0, delta: {}, finish_reason: "stop" }]
    };
  }

  private async createNonStreamingChatCompletion(
    params: ChatCompletionsCreateParams
  ): Promise<ChatCompletion> {
    const parsed = parseMessages(params.messages);
    if (!parsed.prompt) {
      throw new AFMBError("INVALID_REQUEST", "messages must include textual user/assistant content");
    }

    const mode = params.afmb_mode ?? this.defaultCompatMode;
    const tags = buildCompatTags(mode, params.tags);

    let text = "";
    let model = params.model ?? this.defaultModel ?? "apple.foundation-models.default";
    let usage = { prompt_tokens: 0, completion_tokens: 0 };

    if (mode === "basic") {
      const result = await this.generateStructured<Record<string, unknown>>({
        prompt: parsed.prompt,
        system: parsed.system,
        model: params.model ?? this.defaultModel,
        temperature: params.temperature,
        max_tokens: params.max_tokens,
        tags,
        schema: BASIC_COMPLETION_SCHEMA
      });
      text = String(result.object.output ?? "");
      model = result.model;
      usage = result.usage;
    } else {
      const result = await this.generate({
        prompt: parsed.prompt,
        system: parsed.system,
        model: params.model ?? this.defaultModel,
        temperature: params.temperature,
        max_tokens: params.max_tokens,
        tags
      });
      text = result.text;
      model = result.model;
      usage = result.usage;
    }

    return toChatCompletion({
      text,
      model,
      promptTokens: usage.prompt_tokens,
      completionTokens: usage.completion_tokens
    });
  }

  async shutdown(): Promise<void> {
    await this.request("shutdown", {});
  }

  private async request(
    method: string,
    params: Record<string, unknown>
  ): Promise<Record<string, unknown>> {
    const release = await this.acquireQueueSlot();
    try {
      await this.start();
      const { requestId, responsePromise } = this.sendRequest(method, params);
      try {
        return await this.withTimeout(responsePromise);
      } finally {
        this.pending.delete(requestId);
      }
    } finally {
      release();
    }
  }

  private async *streamRequest(
    method: string,
    params: Record<string, unknown>
  ): AsyncGenerator<StreamEvent, void, unknown> {
    const release = await this.acquireQueueSlot();

    try {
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
    } finally {
      release();
    }
  }

  private async acquireQueueSlot(): Promise<() => void> {
    if (!this.queueEnabled) {
      return () => {};
    }

    const totalQueued = this.queueRunning + this.queueWaiting;
    if (totalQueued >= this.maxQueueSize) {
      throw new AFMBError(
        "QUEUE_FULL",
        `Request queue is full (${totalQueued}/${this.maxQueueSize})`,
        true
      );
    }

    if (this.queueRunning < this.maxConcurrentRequests && this.queueWaiting === 0) {
      this.queueRunning += 1;
      return this.makeRelease();
    }

    this.queueWaiting += 1;

    return new Promise<() => void>((resolve, reject) => {
      const waiter: {
        resolve: (release: () => void) => void;
        reject: (error: AFMBError) => void;
        timer?: NodeJS.Timeout;
      } = {
        resolve: (release: () => void) => resolve(release),
        reject: (error: AFMBError) => reject(error)
      };

      if (typeof this.queueTimeoutMs === "number" && this.queueTimeoutMs > 0) {
        waiter.timer = setTimeout(() => {
          const index = this.queueWaiters.indexOf(waiter);
          if (index >= 0) {
            this.queueWaiters.splice(index, 1);
            this.queueWaiting = Math.max(0, this.queueWaiting - 1);
          }
          waiter.reject(
            new AFMBError(
              "QUEUE_TIMEOUT",
              `Timed out waiting for request slot after ${this.queueTimeoutMs}ms`,
              true
            )
          );
        }, this.queueTimeoutMs);
      }

      this.queueWaiters.push(waiter);
      this.drainQueueWaiters();
    });
  }

  private makeRelease(): () => void {
    let released = false;
    return () => {
      if (released) {
        return;
      }
      released = true;
      this.queueRunning = Math.max(0, this.queueRunning - 1);
      this.drainQueueWaiters();
    };
  }

  private drainQueueWaiters(): void {
    if (!this.queueEnabled) {
      return;
    }
    while (this.queueRunning < this.maxConcurrentRequests && this.queueWaiters.length > 0) {
      const waiter = this.queueWaiters.shift();
      if (!waiter) {
        break;
      }
      if (waiter.timer) {
        clearTimeout(waiter.timer);
      }
      this.queueWaiting = Math.max(0, this.queueWaiting - 1);
      this.queueRunning += 1;
      waiter.resolve(this.makeRelease());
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
    this.rejectQueueWaiters("BRIDGE_STARTUP", "Worker terminated while waiting for queue slot");
  }

  private rejectQueueWaiters(code: string, message: string): void {
    while (this.queueWaiters.length > 0) {
      const waiter = this.queueWaiters.shift();
      if (!waiter) {
        break;
      }
      if (waiter.timer) {
        clearTimeout(waiter.timer);
      }
      waiter.reject(new AFMBError(code, message, true));
    }
    this.queueWaiting = 0;
    this.queueRunning = 0;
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

function parseMessages(messages: ChatCompletionsCreateParams["messages"]): {
  system?: string;
  prompt: string;
} {
  if (!Array.isArray(messages) || messages.length === 0) {
    throw new AFMBError("INVALID_REQUEST", "messages must be a non-empty array");
  }

  const systemParts: string[] = [];
  const promptParts: string[] = [];
  for (const message of messages) {
    const role = message.role ?? "user";
    const text = contentToText(message.content);
    if (!text) {
      continue;
    }
    if (role === "system") {
      systemParts.push(text);
      continue;
    }
    promptParts.push(`${role}: ${text}`);
  }

  return {
    system: systemParts.length ? systemParts.join("\n") : undefined,
    prompt: promptParts.join("\n").trim()
  };
}

function contentToText(content: ChatCompletionsCreateParams["messages"][number]["content"]): string {
  if (typeof content === "string") {
    return content;
  }
  if (!Array.isArray(content)) {
    return "";
  }

  const parts: string[] = [];
  for (const item of content) {
    if (item?.type === "text" && typeof item.text === "string") {
      parts.push(item.text);
    }
  }
  return parts.join("\n");
}

function buildCompatTags(
  mode: CompatMode,
  incoming?: Record<string, unknown>
): Record<string, unknown> {
  return {
    compat_api: "chat_completions",
    compat_mode: mode,
    ...(incoming ?? {})
  };
}

function toChatCompletion(input: {
  text: string;
  model: string;
  promptTokens: number;
  completionTokens: number;
}): ChatCompletion {
  const created = Math.floor(Date.now() / 1000);
  return {
    id: `chatcmpl_${randomId()}`,
    object: "chat.completion",
    created,
    model: input.model,
    choices: [
      {
        index: 0,
        message: { role: "assistant", content: input.text },
        finish_reason: "stop"
      }
    ],
    usage: {
      prompt_tokens: input.promptTokens,
      completion_tokens: input.completionTokens,
      total_tokens: input.promptTokens + input.completionTokens
    }
  };
}

function randomId(): string {
  return Math.random().toString(36).slice(2, 12) + Math.random().toString(36).slice(2, 12);
}

function compact(value: Record<string, unknown>): Record<string, unknown> {
  return Object.fromEntries(Object.entries(value).filter(([, v]) => v !== undefined));
}

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
