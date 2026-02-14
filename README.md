# Apple Foundation Model Bridge (AFMB)

## What It Is
AFMB is a local bridge that lets non-Swift apps use Apple Foundation Models through a shared JSON-RPC protocol.

This repository contains:
- `bridge-swift/`: the worker process (`afmb-worker`) that talks to Apple Foundation Models
- `python-sdk/`: Python SDK (`afmb`)
- `typescript-sdk/`: TypeScript/Node SDK (`@afmb/client`)
- `spec/`: protocol, error, and schema-compat specs

AFMB is Foundation Models-only. There is no fallback provider in the worker.

## Why It May Be Useful
AFMB is useful when you want to:
- call Apple Foundation Models from Python or Node code
- use one local integration model (worker + SDK) instead of app-specific glue code
- use structured outputs with one schema subset across SDKs
- reuse OpenAI-style chat-completions call shape at SDK level (`client.chat.completions...`)

## System Requirements
- macOS with Apple Foundation Models support available on the machine/runtime
- Swift toolchain capable of building the worker (`swift build`)
- Python 3.11+ (for `python-sdk`)
- Node.js 20+ (for `typescript-sdk`)

If Foundation Models are unavailable on the device, requests fail with `MODEL_UNAVAILABLE`.

## How It Works (High Level)
1. Your Python/TypeScript app creates an AFMB client.
2. The client starts `afmb-worker` as a subprocess.
3. Client and worker communicate over stdio using JSON-RPC.
4. Worker calls Apple Foundation Models and returns generation/stream events.
5. SDK maps results/errors to language-native types.

Structured generation flow:
- SDK sends JSON Schema to worker.
- Worker normalizes/validates supported schema subset.
- Worker compiles schema to `DynamicGenerationSchema`.
- Returned structured content is validated against schema before response.

Supported schema subset is documented in `spec/schema-compat.md`.

## How To Use
### 1) Build the worker
```bash
cd bridge-swift
swift build -c release
export AFMB_WORKER_PATH="$(find .build -type f -name afmb-worker -perm -111 | grep -v '.dSYM/' | head -n 1)"
cd ..
```

### 2) Python SDK
```bash
cd python-sdk
python3 -m pip install -e ".[dev,litellm]"
python -m pytest -q
```

Minimal usage:
```python
from afmb import AFMBSyncClient

with AFMBSyncClient() as client:
    result = client.generate(prompt="Summarize this text.")
    print(result.text)
```

### 3) TypeScript SDK
```bash
cd typescript-sdk
npm install
npm test
npm run build
```

Minimal usage:
```ts
import { AFMBClient } from "@afmb/client";

const client = new AFMBClient();
await client.start();
const result = await client.generate({ prompt: "Summarize this text." });
console.log(result.text);
await client.close();
```

## OpenAI-Style Compatibility
Both SDKs provide OpenAI-style chat-completions methods directly (SDK-level, not HTTP server):
- Python: `client.chat.completions.create(...)`
- TypeScript: `client.chat.completions.create(...)`

Modes:
- `basic` (default): wraps output via a minimal structured schema with one string field (`output`)
- `native`: uses direct generation behavior

## Queue / Backpressure Defaults
Python and TypeScript SDK defaults:
- queue enabled: `true`
- max concurrent requests: `1`
- max queue size: `100`
- queue timeout: disabled (wait indefinitely)

## Debugging
Set:
- `AFMB_DEBUG=1` to enable verbose SDK/worker logging

## Repository Layout
- `bridge-swift/`: worker implementation
- `python-sdk/`: Python package and tests
- `typescript-sdk/`: TypeScript package and tests
- `scripts/`: local demos (including LiteLLM integration demo)
- `spec/`: protocol and compatibility docs
- `docs/`: additional implementation/release notes
