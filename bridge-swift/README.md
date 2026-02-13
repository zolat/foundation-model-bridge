# AFMB Swift Worker

`afmb-worker` is a local stdio JSON-RPC server for AFMB SDK clients.

## Build

```bash
swift build -c release
```

## Run manually

```bash
printf '%s\n' '{"jsonrpc":"2.0","id":"1","method":"initialize","params":{}}' | .build/release/afmb-worker
```

## Provider boundary

The worker uses a `ModelProvider` protocol so the runtime implementation can be swapped without changing the protocol surface.
Current implementation is Apple Foundation Models-only and returns `MODEL_UNAVAILABLE` on unsupported runtime/device configurations.
