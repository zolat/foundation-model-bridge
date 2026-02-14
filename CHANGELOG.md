# Changelog

All notable changes to this project will be documented in this file.

## [0.1.0] - 2026-02-13

### Added
- Foundation Models-only Swift worker with JSON-RPC stdio protocol.
- Python SDK and TypeScript SDK with parity for:
  - `generate`
  - `generate_structured`
  - streaming variants
  - OpenAI-style SDK chat completions (`chat.completions.create` / stream)
- Schema normalization for dynamic structured generation compatibility.
- SDK-level OpenAI-style compatibility modes:
  - `basic` (single `output` field schema)
  - `native` (direct generation path)
- Python LiteLLM custom provider integration:
  - `afmb.litellm_provider.AFMBLiteLLM`
  - `register_litellm_provider(...)`
  - structured response mapping from LiteLLM `response_format` JSON schema to AFMB structured generation.
- Demo scripts:
  - `scripts/demo.py`
  - `scripts/litellm_demo.py`
- Optional client-side queue/backpressure controls in Python and TypeScript SDKs:
  - configurable concurrency limits
  - queue size limits
  - queue wait timeout handling (`QUEUE_FULL` / `QUEUE_TIMEOUT`)

### Changed
- Removed fallback/multi-provider behavior; AFMB is now Foundation Models-only by design.
- Improved demo worker-path handling to avoid selecting `.dSYM` artifacts.

### Notes
- Unsupported runtimes/devices return `MODEL_UNAVAILABLE`.
- Apple runtime policy may block output and return `GENERATION_FAILED`.
