import { spawn, type ChildProcessWithoutNullStreams } from "node:child_process";
import { createInterface, type Interface } from "node:readline";

import {
  AFMBError,
  BridgeStartupError,
  RequestTimeoutError,
  errorFromPayload
} from "../errors";
import { parseStructuredOutput, schemaToJSONSchema } from "../schema";
import type {
  AFMBSubsetSchema,
  ChatCompletion,
  ChatCompletionChunk,
  ChatCompletionsCreateParams,
  GenerateOptions,
  GenerateResult,
  InferStructuredOutput,
  JSONSchema,
  StreamEvent,
  StructuredGenerateOptions,
  StructuredGenerateResult
} from "../types";
import type { ZodTypeAny } from "zod";
import { BASIC_COMPLETION_SCHEMA } from "./constants";
import { buildCompatTags, parseMessages, toChatCompletion } from "./chat-compat";
import { compact, isObject, parseGenerateResult, parseUsage } from "./protocol";
import { QueueController } from "./queue-controller";
import { createStreamQueue, pushStreamQueue, readStreamQueue, type StreamQueue } from "./stream-queue";
import type { AFMBClientOptions } from "./options";
import type { PendingRequest } from "./pending-request";

/** Async TypeScript client for the Apple Foundation Model Bridge worker. */
export class AFMBClient {
  private readonly workerCmd: string[];
  private readonly timeoutMs: number;
  private readonly debug: boolean;
  private readonly defaultModel?: string;
  private readonly defaultCompatMode: "basic" | "native";
  private readonly queueController: QueueController;

  private process?: ChildProcessWithoutNullStreams;
  private rl?: Interface;
  private pending = new Map<string, PendingRequest>();
  private requestCounter = 0;

  /** OpenAI-compatible chat-completions namespace. */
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
    this.queueController = new QueueController({
      enabled: options.queueEnabled ?? true,
      maxConcurrentRequests: options.maxConcurrentRequests ?? 1,
      maxQueueSize: options.maxQueueSize ?? 100,
      queueTimeoutMs: options.queueTimeoutMs
    });
  }

  /** Start the worker process and initialize the bridge session. */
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

  /** Gracefully shut down the worker process and release resources. */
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
    this.queueController.rejectWaiters(
      "INTERNAL_ERROR",
      "Client closed while waiting for queue slot"
    );
  }

  /** Initialize the worker session and return capability metadata. */
  async initialize(): Promise<Record<string, unknown>> {
    return this.request("initialize", {});
  }

  /** Return available Foundation Models reported by the worker. */
  async listModels(): Promise<Array<Record<string, unknown>>> {
    const result = await this.request("list_models", {});
    return Array.isArray(result.models) ? (result.models as Array<Record<string, unknown>>) : [];
  }

  /** Generate text from a prompt. */
  async generate(options: GenerateOptions): Promise<GenerateResult> {
    const result = await this.request("generate", options);
    return parseGenerateResult(result);
  }

  /** Generate a schema-constrained object from a prompt. */
  async generateStructured<TSchema extends ZodTypeAny | AFMBSubsetSchema>(
    options: StructuredGenerateOptions<TSchema>
  ): Promise<StructuredGenerateResult<InferStructuredOutput<TSchema>>>;
  async generateStructured<TOutput = unknown>(
    options: StructuredGenerateOptions<JSONSchema>
  ): Promise<StructuredGenerateResult<TOutput>>;
  async generateStructured(
    options: StructuredGenerateOptions<ZodTypeAny | JSONSchema>
  ): Promise<StructuredGenerateResult<unknown>> {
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

    const parsedObject = parseStructuredOutput(payload, schema as ZodTypeAny | JSONSchema);

    return {
      object: parsedObject,
      model: String(result.model ?? ""),
      usage: parseUsage(result.usage),
      tags: isObject(result.tags) ? result.tags : undefined
    };
  }

  /** Stream incremental text generation events. */
  async *streamGenerate(options: GenerateOptions): AsyncGenerator<StreamEvent, void, unknown> {
    yield* this.streamRequest("stream_generate", options);
  }

  /** Stream incremental structured generation events. */
  async *streamGenerateStructured(
    options: StructuredGenerateOptions<ZodTypeAny | AFMBSubsetSchema | JSONSchema>
  ): AsyncGenerator<StreamEvent, void, unknown> {
    const { schema, ...rest } = options;
    yield* this.streamRequest("stream_generate_structured", {
      ...rest,
      schema: schemaToJSONSchema(schema)
    });
  }

  /** Create either a streaming or non-streaming OpenAI-style chat completion response. */
  createChatCompletion(
    params: ChatCompletionsCreateParams
  ): Promise<ChatCompletion> | AsyncGenerator<ChatCompletionChunk> {
    if (params.stream) {
      return this.streamChatCompletion(params);
    }
    return this.createNonStreamingChatCompletion(params);
  }

  /** Stream OpenAI-style chat completion chunks. */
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

    const completionId = `chatcmpl_${Math.random().toString(36).slice(2, 12)}${Math.random()
      .toString(36)
      .slice(2, 12)}`;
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
      const result = await this.generateStructured({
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

  /** Request worker shutdown over the bridge protocol. */
  async shutdown(): Promise<void> {
    await this.request("shutdown", {});
  }

  private async request(
    method: string,
    params: Record<string, unknown>
  ): Promise<Record<string, unknown>> {
    const release = await this.queueController.acquire();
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
    const release = await this.queueController.acquire();

    try {
      await this.start();
      const queue = createStreamQueue();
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

          const event = await this.withTimeout(readStreamQueue(queue));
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

  /** Send a raw JSON-RPC request frame to the worker process. */
  sendRequest(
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
      pushStreamQueue(pending.streamQueue, {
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
        pushStreamQueue(pending.streamQueue, {
          type: "error",
          payload: { error: message.error }
        });
      }
      return;
    }

    const result = isObject(message.result) ? message.result : {};
    pending.resolve(result);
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
    this.queueController.rejectWaiters(
      "BRIDGE_STARTUP",
      "Worker terminated while waiting for queue slot"
    );
  }
}
