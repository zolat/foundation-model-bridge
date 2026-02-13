# Quickstart

## 1. Build worker

```bash
cd bridge-swift
swift build -c release
```

Set worker path for SDKs:

```bash
export AFMB_WORKER_PATH="$(pwd)/.build/release/afmb-worker"
```

If requests return `MODEL_UNAVAILABLE`, the current runtime/device does not support Apple Foundation Models.
If requests return `GENERATION_FAILED` with `Detected content likely to be unsafe`, output is being blocked by model policy.

## 2. Python

```bash
cd ../python-sdk
python3 -m pip install -e .[dev]
python -m pytest
python ../examples/python/structured_invoice.py
python ../examples/python/real_model_probe.py
```

Interactive demo:

```bash
cd ..
./scripts/demo.sh repl
```

OpenAI-style SDK usage:

```python
from afmb import AFMBSyncClient

with AFMBSyncClient(default_model="apple.foundation-models.default") as client:
    completion = client.chat.completions.create(
        messages=[{"role": "user", "content": "Explain embeddings in one sentence."}],
        afmb_mode="basic",  # default
    )
    print(completion["choices"][0]["message"]["content"])
```

## 3. TypeScript

```bash
cd ../typescript-sdk
npm install
npm test
npm run build
node ../examples/typescript/structuredInvoice.mjs
node ../examples/typescript/realModelProbe.mjs
```

OpenAI-style SDK usage:

```ts
import { AFMBClient } from "@afmb/client";

const client = new AFMBClient({ defaultModel: "apple.foundation-models.default" });
const completion = await client.chat.completions.create({
  messages: [{ role: "user", content: "Explain embeddings in one sentence." }],
  afmb_mode: "basic" // default
});
console.log(completion.choices[0].message.content);
await client.close();
```
