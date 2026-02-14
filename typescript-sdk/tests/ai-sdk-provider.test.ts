import type { LanguageModelV3CallOptions } from "@ai-sdk/provider";
import { UnsupportedFunctionalityError } from "@ai-sdk/provider";
import { generateText } from "ai";
import { describe, expect, it } from "vitest";

import { createAFMBAISDKProvider } from "../src/ai-sdk";
import type { AFMBLanguageModelClient } from "../src/ai-sdk";
import type { GenerateOptions, StreamEvent, StructuredGenerateOptions } from "../src/types";

class StubAFMBClient implements AFMBLanguageModelClient {
  lastGenerateOptions?: GenerateOptions;
  lastStructuredOptions?: StructuredGenerateOptions<Record<string, unknown>>;
  streamEvents: StreamEvent[] = [];
  text = "stub text";
  structuredObject: Record<string, unknown> = { value: "ok" };

  async generate(options: GenerateOptions) {
    this.lastGenerateOptions = options;
    return {
      text: this.text,
      model: options.model ?? "apple.foundation-models.default",
      usage: { prompt_tokens: 4, completion_tokens: 2 }
    };
  }

  async generateStructured<T>(
    options: StructuredGenerateOptions<Record<string, unknown>>
  ): Promise<{ object: T; model: string; usage: { prompt_tokens: number; completion_tokens: number } }> {
    this.lastStructuredOptions = options;
    return {
      object: this.structuredObject as T,
      model: options.model ?? "apple.foundation-models.default",
      usage: { prompt_tokens: 5, completion_tokens: 3 }
    };
  }

  async *streamGenerate(_options: GenerateOptions): AsyncGenerator<StreamEvent, void, unknown> {
    for (const event of this.streamEvents) {
      yield event;
    }
  }

  async *streamGenerateStructured(
    _options: StructuredGenerateOptions<Record<string, unknown>>
  ): AsyncGenerator<StreamEvent, void, unknown> {
    for (const event of this.streamEvents) {
      yield event;
    }
  }
}

describe("AFMB AI SDK provider", () => {
  it("maps non-streaming text generation to AFMB generate", async () => {
    const client = new StubAFMBClient();
    client.text = "hello from afmb";

    const provider = createAFMBAISDKProvider({
      clientFactory: () => client
    });

    const model = provider("apple.foundation-models.default");
    const result = await model.doGenerate({
      prompt: [
        { role: "system", content: "Be concise." },
        { role: "user", content: [{ type: "text", text: "Say hi." }] }
      ]
    });

    expect(client.lastGenerateOptions?.system).toContain("Be concise.");
    expect(client.lastGenerateOptions?.prompt).toContain("user: Say hi.");
    expect(result.content[0]).toEqual({ type: "text", text: "hello from afmb" });
    expect(result.usage.inputTokens.total).toBe(4);
    expect(result.usage.outputTokens.total).toBe(2);
  });

  it("uses structured generation for JSON response format", async () => {
    const client = new StubAFMBClient();
    client.structuredObject = { label: "ok", score: 1 };

    const provider = createAFMBAISDKProvider({
      clientFactory: () => client
    });

    const model = provider("apple.foundation-models.default");
    const result = await model.doGenerate({
      prompt: [{ role: "user", content: [{ type: "text", text: "Return JSON." }] }],
      responseFormat: {
        type: "json",
        schema: {
          type: "object",
          properties: {
            label: { type: "string" },
            score: { type: "number" }
          },
          required: ["label", "score"]
        }
      }
    });

    expect(client.lastStructuredOptions?.schema).toMatchObject({
      type: "object"
    });
    expect(result.content[0]).toEqual({
      type: "text",
      text: JSON.stringify({ label: "ok", score: 1 })
    });
  });

  it("applies providerOptions.afmb overrides", async () => {
    const client = new StubAFMBClient();
    client.structuredObject = { output: "basic mode text" };

    const provider = createAFMBAISDKProvider({
      clientFactory: () => client,
      defaultMode: "native"
    });

    const model = provider("apple.foundation-models.default");
    const result = await model.doGenerate({
      prompt: [{ role: "user", content: [{ type: "text", text: "Say one line." }] }],
      providerOptions: {
        afmb: {
          mode: "basic",
          system: "Be short.",
          tags: { test: "yes" }
        }
      }
    });

    expect(client.lastStructuredOptions?.system).toContain("Be short.");
    expect(client.lastStructuredOptions?.tags).toEqual({ test: "yes" });
    expect(result.content[0]).toEqual({ type: "text", text: "basic mode text" });
  });

  it("emits v3 stream parts from AFMB stream events", async () => {
    const client = new StubAFMBClient();
    client.streamEvents = [
      { type: "token", payload: { text: "hello " } },
      { type: "token", payload: { text: "world" } },
      { type: "usage", payload: { prompt_tokens: 9, completion_tokens: 4 } },
      { type: "done", payload: null }
    ];

    const provider = createAFMBAISDKProvider({
      clientFactory: () => client
    });

    const model = provider("apple.foundation-models.default");
    const streamResult = await model.doStream({
      prompt: [{ role: "user", content: [{ type: "text", text: "Say hello." }] }]
    });

    const parts = await readAll(streamResult.stream);
    expect(parts[0]).toMatchObject({ type: "stream-start" });
    expect(parts[1]).toMatchObject({ type: "text-start" });
    expect(parts[2]).toMatchObject({ type: "text-delta", delta: "hello " });
    expect(parts[3]).toMatchObject({ type: "text-delta", delta: "world" });
    expect(parts[4]).toMatchObject({ type: "text-end" });
    expect(parts[5]).toMatchObject({
      type: "finish",
      usage: {
        inputTokens: { total: 9 },
        outputTokens: { total: 4 }
      }
    });
  });

  it("rejects tool-calling requests", async () => {
    const provider = createAFMBAISDKProvider({
      clientFactory: () => new StubAFMBClient()
    });
    const model = provider("apple.foundation-models.default");

    await expect(
      model.doGenerate({
        prompt: [{ role: "user", content: [{ type: "text", text: "Call a tool." }] }],
        tools: [{ type: "function", name: "weather", inputSchema: { type: "object" } }]
      } as LanguageModelV3CallOptions)
    ).rejects.toBeInstanceOf(UnsupportedFunctionalityError);
  });

  it("works with ai generateText", async () => {
    const client = new StubAFMBClient();
    client.text = "integration ok";

    const provider = createAFMBAISDKProvider({
      clientFactory: () => client
    });

    const result = await generateText({
      model: provider("apple.foundation-models.default"),
      prompt: "Say integration."
    });

    expect(result.text).toBe("integration ok");
  });
});

async function readAll<T>(stream: ReadableStream<T>): Promise<T[]> {
  const reader = stream.getReader();
  const values: T[] = [];
  while (true) {
    const chunk = await reader.read();
    if (chunk.done) {
      break;
    }
    values.push(chunk.value);
  }
  return values;
}
