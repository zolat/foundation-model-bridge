import type {
  LanguageModelV3,
  LanguageModelV3CallOptions,
  LanguageModelV3FinishReason,
  LanguageModelV3GenerateResult,
  LanguageModelV3StreamPart,
  LanguageModelV3StreamResult
} from "@ai-sdk/provider";
import { UnsupportedFunctionalityError } from "@ai-sdk/provider";

import type { CompatMode, Usage } from "../types";
import { BASIC_COMPLETION_SCHEMA, RELAXED_OBJECT_SCHEMA } from "./basic-schema";
import { flattenPrompt } from "./prompt";
import { resolveAFMBProviderOptions } from "./provider-options";
import type { AFMBLanguageModelClient } from "./types";
import { emptyLanguageModelUsage, toLanguageModelUsage } from "./usage";
import { unsupportedOptionWarnings } from "./warnings";

const STOP_FINISH_REASON: LanguageModelV3FinishReason = {
  unified: "stop",
  raw: "stop"
};

type AFMBLanguageModelV3Options = {
  providerName: string;
  modelId: string;
  defaultMode: CompatMode;
  getClient: () => AFMBLanguageModelClient;
};

/** LanguageModelV3 adapter that maps AI SDK calls to AFMB client operations. */
export class AFMBLanguageModelV3 implements LanguageModelV3 {
  readonly specificationVersion = "v3" as const;
  readonly provider: string;
  readonly modelId: string;
  readonly supportedUrls: Record<string, RegExp[]> = {};

  private readonly getClient: () => AFMBLanguageModelClient;
  private readonly defaultMode: CompatMode;

  constructor(options: AFMBLanguageModelV3Options) {
    this.provider = options.providerName;
    this.modelId = options.modelId;
    this.getClient = options.getClient;
    this.defaultMode = options.defaultMode;
  }

  /** Handle non-streaming AI SDK generation calls through AFMB. */
  async doGenerate(options: LanguageModelV3CallOptions): Promise<LanguageModelV3GenerateResult> {
    assertNoToolCalling(options);

    const providerOptions = resolveAFMBProviderOptions(options.providerOptions);
    const flattened = flattenPrompt({
      prompt: options.prompt,
      additionalSystem: providerOptions.system
    });

    const warnings = unsupportedOptionWarnings(options);
    const tags = providerOptions.tags;
    const temperature = options.temperature;
    const maxTokens = options.maxOutputTokens;
    const mode = providerOptions.mode ?? this.defaultMode;
    const client = this.getClient();

    if (options.responseFormat?.type === "json") {
      const schema = toStructuredSchema(options.responseFormat.schema);
      const result = await client.generateStructured({
        prompt: flattened.prompt,
        system: flattened.system,
        model: this.modelId,
        temperature,
        max_tokens: maxTokens,
        tags,
        schema
      });
      return {
        content: [{ type: "text", text: JSON.stringify(result.object) }],
        finishReason: STOP_FINISH_REASON,
        usage: toLanguageModelUsage(result.usage),
        warnings
      };
    }

    if (mode === "basic") {
      const result = await client.generateStructured<{ output?: string }>({
        prompt: flattened.prompt,
        system: flattened.system,
        model: this.modelId,
        temperature,
        max_tokens: maxTokens,
        tags,
        schema: BASIC_COMPLETION_SCHEMA
      });
      return {
        content: [{ type: "text", text: String(result.object.output ?? "") }],
        finishReason: STOP_FINISH_REASON,
        usage: toLanguageModelUsage(result.usage),
        warnings
      };
    }

    const result = await client.generate({
      prompt: flattened.prompt,
      system: flattened.system,
      model: this.modelId,
      temperature,
      max_tokens: maxTokens,
      tags
    });

    return {
      content: [{ type: "text", text: result.text }],
      finishReason: STOP_FINISH_REASON,
      usage: toLanguageModelUsage(result.usage),
      warnings
    };
  }

  /** Handle streaming AI SDK generation calls through AFMB. */
  async doStream(options: LanguageModelV3CallOptions): Promise<LanguageModelV3StreamResult> {
    assertNoToolCalling(options);

    const providerOptions = resolveAFMBProviderOptions(options.providerOptions);
    const flattened = flattenPrompt({
      prompt: options.prompt,
      additionalSystem: providerOptions.system
    });

    const warnings = unsupportedOptionWarnings(options);
    const tags = providerOptions.tags;
    const temperature = options.temperature;
    const maxTokens = options.maxOutputTokens;
    const mode = providerOptions.mode ?? this.defaultMode;
    const client = this.getClient();
    const textId = nextTextId();

    const stream = new ReadableStream<LanguageModelV3StreamPart>({
      start: (controller) => {
        void (async () => {
          let usage = emptyLanguageModelUsage();
          let lastStructuredOutput = "";
          try {
            controller.enqueue({ type: "stream-start", warnings });
            controller.enqueue({ type: "text-start", id: textId });

            if (options.responseFormat?.type === "json") {
              const schema = toStructuredSchema(options.responseFormat.schema);
              const structuredStream = client.streamGenerateStructured({
                prompt: flattened.prompt,
                system: flattened.system,
                model: this.modelId,
                temperature,
                max_tokens: maxTokens,
                tags,
                schema
              });

              for await (const event of structuredStream) {
                if (options.abortSignal?.aborted) {
                  break;
                }
                const nextUsage = usageFromStreamEvent(event.payload);
                if (nextUsage) {
                  usage = toLanguageModelUsage(nextUsage);
                  continue;
                }
                if (event.type === "partial_structured" && isObject(event.payload)) {
                  const current = JSON.stringify(event.payload);
                  const delta = diffDelta(lastStructuredOutput, current);
                  lastStructuredOutput = current;
                  if (delta) {
                    controller.enqueue({ type: "text-delta", id: textId, delta });
                  }
                  continue;
                }
                if (event.type === "error" && isObject(event.payload)) {
                  const detail = String(event.payload.message ?? "Generation failed");
                  throw new Error(detail);
                }
                if (event.type === "done") {
                  break;
                }
              }
            } else if (mode === "basic") {
              const structuredStream = client.streamGenerateStructured({
                prompt: flattened.prompt,
                system: flattened.system,
                model: this.modelId,
                temperature,
                max_tokens: maxTokens,
                tags,
                schema: BASIC_COMPLETION_SCHEMA
              });

              for await (const event of structuredStream) {
                if (options.abortSignal?.aborted) {
                  break;
                }
                const nextUsage = usageFromStreamEvent(event.payload);
                if (nextUsage) {
                  usage = toLanguageModelUsage(nextUsage);
                  continue;
                }
                if (event.type === "partial_structured" && isObject(event.payload)) {
                  const current = String(event.payload.output ?? "");
                  const delta = diffDelta(lastStructuredOutput, current);
                  lastStructuredOutput = current;
                  if (delta) {
                    controller.enqueue({ type: "text-delta", id: textId, delta });
                  }
                  continue;
                }
                if (event.type === "error" && isObject(event.payload)) {
                  const detail = String(event.payload.message ?? "Generation failed");
                  throw new Error(detail);
                }
                if (event.type === "done") {
                  break;
                }
              }
            } else {
              const nativeStream = client.streamGenerate({
                prompt: flattened.prompt,
                system: flattened.system,
                model: this.modelId,
                temperature,
                max_tokens: maxTokens,
                tags
              });
              for await (const event of nativeStream) {
                if (options.abortSignal?.aborted) {
                  break;
                }
                const nextUsage = usageFromStreamEvent(event.payload);
                if (nextUsage) {
                  usage = toLanguageModelUsage(nextUsage);
                  continue;
                }
                if (event.type === "token" && isObject(event.payload)) {
                  const delta = String(event.payload.text ?? "");
                  if (delta) {
                    controller.enqueue({ type: "text-delta", id: textId, delta });
                  }
                  continue;
                }
                if (event.type === "error" && isObject(event.payload)) {
                  const detail = String(event.payload.message ?? "Generation failed");
                  throw new Error(detail);
                }
                if (event.type === "done") {
                  break;
                }
              }
            }

            controller.enqueue({ type: "text-end", id: textId });
            controller.enqueue({
              type: "finish",
              finishReason: STOP_FINISH_REASON,
              usage
            });
            controller.close();
          } catch (error) {
            controller.enqueue({ type: "error", error });
            controller.close();
          }
        })();
      }
    });

    return { stream };
  }
}

function assertNoToolCalling(options: LanguageModelV3CallOptions): void {
  if (options.tools && options.tools.length > 0) {
    throw new UnsupportedFunctionalityError({
      functionality: "tool-calling",
      message: "AFMB AI SDK provider does not support tool calling."
    });
  }
}

function toStructuredSchema(schema: unknown): Record<string, unknown> {
  return isObject(schema) ? schema : RELAXED_OBJECT_SCHEMA;
}

function usageFromStreamEvent(payload: unknown): Usage | undefined {
  if (!isObject(payload)) {
    return undefined;
  }
  const promptTokens = payload.prompt_tokens;
  const completionTokens = payload.completion_tokens;
  if (typeof promptTokens !== "number" || typeof completionTokens !== "number") {
    return undefined;
  }
  return {
    prompt_tokens: promptTokens,
    completion_tokens: completionTokens
  };
}

function diffDelta(previous: string, current: string): string {
  if (current.startsWith(previous)) {
    return current.slice(previous.length);
  }
  return current;
}

function isObject(value: unknown): value is Record<string, any> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function nextTextId(): string {
  return `txt_${Math.random().toString(36).slice(2, 12)}`;
}
