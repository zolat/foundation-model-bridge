import { describe, expect, it } from "vitest";

import { AFMBClient } from "../src/client";

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function makeStubbedClient(
  options: ConstructorParameters<typeof AFMBClient>[0],
  delayMs: number
): AFMBClient {
  const client = new AFMBClient({
    workerCmd: ["fake-worker"],
    ...options
  }) as unknown as {
    start: () => Promise<void>;
    sendRequest: (
      method: string,
      params: Record<string, unknown>
    ) => { requestId: string; responsePromise: Promise<Record<string, unknown>> };
  } & AFMBClient;

  client.start = async () => {};

  let requestCounter = 0;
  client.sendRequest = (_method, _params) => {
    requestCounter += 1;
    return {
      requestId: `req_${requestCounter}`,
      responsePromise: new Promise((resolve) => {
        setTimeout(() => {
          resolve({
            text: "ok",
            model: "apple.foundation-models.default",
            usage: { prompt_tokens: 1, completion_tokens: 1 }
          });
        }, delayMs);
      })
    };
  };

  return client;
}

describe("request queue", () => {
  it("returns QUEUE_FULL when queue capacity is exceeded", async () => {
    const client = makeStubbedClient(
      {
        queueEnabled: true,
        maxConcurrentRequests: 1,
        maxQueueSize: 2,
        queueTimeoutMs: 500
      },
      80
    );

    const p1 = client.generate({ prompt: "one" });
    const p2 = client.generate({ prompt: "two" });
    await sleep(5);
    const p3 = client.generate({ prompt: "three" });

    await expect(p3).rejects.toMatchObject({ code: "QUEUE_FULL" });
    await expect(p1).resolves.toMatchObject({ text: "ok" });
    await expect(p2).resolves.toMatchObject({ text: "ok" });
  });

  it("returns QUEUE_TIMEOUT when waiting exceeds queue timeout", async () => {
    const client = makeStubbedClient(
      {
        queueEnabled: true,
        maxConcurrentRequests: 1,
        maxQueueSize: 2,
        queueTimeoutMs: 10
      },
      80
    );

    const p1 = client.generate({ prompt: "one" });
    await sleep(1);
    const p2 = client.generate({ prompt: "two" });

    await expect(p2).rejects.toMatchObject({ code: "QUEUE_TIMEOUT" });
    await expect(p1).resolves.toMatchObject({ text: "ok" });
  });

  it("allows burst requests when queue is disabled", async () => {
    const client = makeStubbedClient(
      {
        queueEnabled: false,
        maxConcurrentRequests: 1,
        maxQueueSize: 1
      },
      20
    );

    const results = await Promise.all([
      client.generate({ prompt: "one" }),
      client.generate({ prompt: "two" }),
      client.generate({ prompt: "three" })
    ]);

    expect(results).toHaveLength(3);
    expect(results[0].text).toBe("ok");
    expect(results[1].text).toBe("ok");
    expect(results[2].text).toBe("ok");
  });
});

