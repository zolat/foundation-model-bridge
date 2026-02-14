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
