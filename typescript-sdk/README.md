# @afmb/client

TypeScript/Node client for Apple Foundation Model Bridge.

## Install

```bash
npm install @afmb/client
```

## Usage

```ts
import { AFMBClient } from "@afmb/client";

const client = new AFMBClient();
await client.start();
const result = await client.generate({ prompt: "Summarize this text" });
console.log(result.text);
await client.close();
```

Queue/backpressure controls (enabled by default):

```ts
const client = new AFMBClient({
  queueEnabled: true,       // set false to disable client queueing
  maxConcurrentRequests: 1,
  maxQueueSize: 100,
  queueTimeoutMs: 5000      // optional
});
```

Set `AFMB_WORKER_PATH` if `afmb-worker` is not on your `PATH`.

OpenAI-style SDK usage:

```ts
import { AFMBClient } from "@afmb/client";

const client = new AFMBClient({ defaultModel: "apple.foundation-models.default" });
const completion = await client.chat.completions.create({
  messages: [{ role: "user", content: "Say hello in one sentence." }],
  afmb_mode: "basic" // default
});
console.log(completion.choices[0].message.content);
await client.close();
```

Structured output with inferred TypeScript type from JSON Schema literals:

```ts
import { AFMBClient } from "@afmb/client";

const schema = {
  type: "object",
  properties: {
    user: {
      type: "object",
      properties: {
        name: { type: "string" },
        age: { type: "integer", minimum: 0 }
      },
      required: ["name"]
    }
  },
  required: ["user"]
} as const;

const client = new AFMBClient();
await client.start();

const result = await client.generateStructured({ prompt: "Return a user object.", schema });
// result.object is inferred from schema (e.g. result.object.user.name is string)
console.log(result.object.user.name);

await client.close();
```

For the strongest guarantees, prefer Zod schemas: you get both compile-time inference and runtime validation.

Vercel AI SDK provider usage:

```ts
import { createAFMBAISDKProvider } from "@afmb/client";
import { generateObject, generateText } from "ai";
import { z } from "zod";

const afmb = createAFMBAISDKProvider({
  workerCmd: [process.env.AFMB_WORKER_PATH ?? "afmb-worker"],
  defaultMode: "native"
});

const textResult = await generateText({
  model: afmb("apple.foundation-models.default"),
  prompt: "Explain why queueing helps on-device models."
});
console.log(textResult.text);

const objectResult = await generateObject({
  model: afmb("apple.foundation-models.default"),
  schema: z.object({
    title: z.string(),
    bullets: z.array(z.string())
  }),
  prompt: "Return a short project update."
});
console.log(objectResult.object);

await afmb.close();
```

Provider-specific options can be passed through `providerOptions.afmb`:

```ts
await generateText({
  model: afmb("apple.foundation-models.default"),
  prompt: "Write one sentence.",
  providerOptions: {
    afmb: {
      mode: "basic",
      system: "Be concise.",
      tags: { project: "demo" }
    }
  }
});
```
