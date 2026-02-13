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

One-shot demos:

```bash
./scripts/demo.sh probe
./scripts/demo.sh generate --prompt "Explain retrieval-augmented generation in one sentence."
./scripts/demo.sh stream --prompt "Write a short haiku about testing."
./scripts/demo.sh structured --prompt "Summarize this release note and extract sentiment/topics."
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
