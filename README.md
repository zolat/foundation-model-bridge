# Apple Foundation Model Bridge (AFMB)

AFMB is a language-agnostic bridge that exposes Apple Foundation Models to external applications through a single local worker process.

V1 ships first-party SDKs for:
- Python (`afmb`)
- TypeScript / Node (`@afmb/client`)

Both SDKs speak the same JSON-RPC protocol over stdio and maintain strict API parity.

## Monorepo Layout

- `bridge-swift/`: Swift worker process (stdio JSON-RPC server)
- `spec/`: Protocol, errors, and schema compatibility docs
- `python-sdk/`: Python 3.11+ client SDK
- `typescript-sdk/`: Node.js 20+ TypeScript SDK
- `examples/`: Matched examples in Python and TypeScript
- `docs/`: Architecture and quickstart docs

## Current State

This implementation provides a production-ready transport/protocol layer and SDK parity scaffolding, including:
- Typed requests/responses/events
- Streaming event protocol
- Typed error mapping
- Structured-output schema transport with JSON Schema normalization (`$defs`/`$ref`/metadata compatibility)
- Optional client-side request queue/backpressure controls (enabled by default)

The Swift worker is Foundation Models-only. If Apple Foundation Models are unavailable on the runtime/device, generation requests fail with `MODEL_UNAVAILABLE`.

## Quick Start

### Build Swift worker

```bash
cd bridge-swift
swift build -c release
export AFMB_WORKER_PATH="$(find .build -type f -name afmb-worker -perm -111 | grep -v '.dSYM/' | head -n 1)"
cd ..
```

### Python SDK (editable install)

```bash
cd python-sdk
python3 -m pip install -e ".[dev,litellm]"
python -m pytest -q
```

### TypeScript SDK

```bash
cd typescript-sdk
npm install
npm test
npm run build
```

## Logging

- Default: minimal logs
- Verbose: set `AFMB_DEBUG=1`

If you see `GENERATION_FAILED` with `Detected content likely to be unsafe`, your runtime is blocking model output and requests are being rejected by model policy.

## OpenAI-Style SDK Mode

AFMB SDKs include OpenAI-style chat completions interfaces directly (no local HTTP server required):

- Python: `client.chat.completions.create(...)`
- TypeScript: `client.chat.completions.create(...)`

`basic` mode is default and wraps generation through a minimal schema with one string field: `output`.
Set `afmb_mode=\"native\"` when calling SDK methods to skip that compatibility wrapping.

For LiteLLM integration, use the Python SDK custom provider helper:

- `from afmb.litellm_provider import register_litellm_provider`
- register globally on `litellm.custom_provider_map` and call model names like `afmb/apple.foundation-models.default`
- JSON schema `response_format` requests map to AFMB structured generation
- tested with LiteLLM `1.81.11`

Quick demo:

```bash
PYTHONPATH=python-sdk/src python scripts/litellm_demo.py --mode native
PYTHONPATH=python-sdk/src python scripts/litellm_demo.py --schema --mode native
PYTHONPATH=python-sdk/src python scripts/litellm_demo.py --stream --mode native
PYTHONPATH=python-sdk/src python scripts/litellm_demo.py --mode native --concurrent 4 --requests 8
```

Queue defaults (Python/TypeScript SDKs):
- enabled by default
- max concurrent requests: `1`
- max queue size: `100`
- queue timeout: disabled (wait indefinitely)

## Compatibility

- macOS target for worker runtime
- Python: 3.11+
- Node.js: 20+

## Release Docs

- Checklist: `docs/release-checklist.md`
- Changelog: `CHANGELOG.md`
