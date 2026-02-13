# AFMB Architecture

AFMB is a protocol-first bridge with one runtime worker and multiple language SDKs.

## Components

1. Swift Worker (`bridge-swift`)
- Runs as a local subprocess.
- Accepts JSON-RPC 2.0 requests on stdin.
- Emits JSON-RPC responses and `stream_event` notifications on stdout.
- Hosts model provider implementation.

2. Python SDK (`python-sdk`)
- Async-first API with sync wrapper.
- Manages worker lifecycle.
- Maps protocol errors to typed Python exceptions.
- Supports Pydantic structured output parsing.

3. TypeScript SDK (`typescript-sdk`)
- Async API for Node.js.
- Manages worker lifecycle via `child_process`.
- Maps protocol errors to typed JS errors.
- Supports Zod structured output parsing.

4. Shared Spec (`spec`)
- Method catalog.
- Error code contract.
- Structured schema compatibility.

## Data Flow

1. SDK sends request frame to worker.
2. Worker executes provider call.
3. Worker emits zero or more stream events.
4. Worker emits final response.
5. SDK maps payload to language-native types.
