import { describe, expect, it } from "vitest";

import { AFMBClient } from "../src/client";
import type { GenerateResult, StreamEvent, StructuredGenerateResult } from "../src/types";

function isAsyncGenerator<T>(
  value: T | AsyncGenerator<unknown, unknown, unknown>
): value is AsyncGenerator<unknown, unknown, unknown> {
  return Symbol.asyncIterator in (value as object);
}

class StubClient extends AFMBClient {
  constructor() {
    super({ workerCmd: ["fake-worker"] });
  }

  async start(): Promise<void> {
    return;
  }

  async generate(_options: any): Promise<GenerateResult> {
    return {
      text: "native text",
      model: "apple.foundation-models.default",
      usage: { prompt_tokens: 3, completion_tokens: 2 }
    };
  }

  async generateStructured<T>(_options: any): Promise<StructuredGenerateResult<T>> {
    return {
      object: { output: "basic text" } as T,
      model: "apple.foundation-models.default",
      usage: { prompt_tokens: 4, completion_tokens: 1 }
    };
  }

  async *streamGenerate(_options: any): AsyncGenerator<StreamEvent, void, unknown> {
    yield { type: "token", payload: { text: "hello " } };
    yield { type: "token", payload: { text: "world" } };
    yield { type: "done", payload: null };
  }

  async *streamGenerateStructured(_options: any): AsyncGenerator<StreamEvent, void, unknown> {
    yield { type: "partial_structured", payload: { output: "structured output" } };
    yield { type: "done", payload: null };
  }
}

describe("chat completions compatibility", () => {
  it("creates non-stream basic completion", async () => {
    const client = new StubClient();
    const completion = await client.chat.completions.create({
      messages: [{ role: "user", content: "Say hi" }]
    });

    if (isAsyncGenerator(completion)) {
      throw new Error("expected non-stream completion");
    }

    expect(completion.object).toBe("chat.completion");
    expect(completion.choices[0].message.content).toBe("basic text");
  });

  it("creates stream native completion chunks", async () => {
    const client = new StubClient();
    const stream = client.chat.completions.create({
      afmb_mode: "native",
      stream: true,
      messages: [{ role: "user", content: "Say hi" }]
    });

    if (!(Symbol.asyncIterator in (stream as object))) {
      throw new Error("expected stream response");
    }

    const chunks: Array<any> = [];
    for await (const chunk of stream as AsyncGenerator<any, void, unknown>) {
      chunks.push(chunk);
    }

    expect(chunks[0].choices[0].delta.role).toBe("assistant");
    expect(chunks[1].choices[0].delta.content).toBe("hello ");
    expect(chunks[chunks.length - 1].choices[0].finish_reason).toBe("stop");
  });
});
