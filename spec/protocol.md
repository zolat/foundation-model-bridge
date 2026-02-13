# AFMB Protocol v1

Transport: newline-delimited JSON-RPC 2.0 frames over stdio.

## Request

```json
{"jsonrpc":"2.0","id":"req_1","method":"generate","params":{}}
```

## Success Response

```json
{"jsonrpc":"2.0","id":"req_1","result":{}}
```

## Error Response

```json
{
  "jsonrpc": "2.0",
  "id": "req_1",
  "error": {
    "code": "GENERATION_FAILED",
    "message": "Generation failed",
    "retryable": false,
    "details": {}
  }
}
```

## Streaming Notification

```json
{
  "jsonrpc": "2.0",
  "method": "stream_event",
  "params": {
    "request_id": "req_2",
    "event": {
      "type": "token",
      "text": "hello"
    }
  }
}
```

## Methods

- `initialize`
- `list_models`
- `generate`
- `generate_structured`
- `stream_generate`
- `stream_generate_structured`
- `shutdown`

## Common Params

- `prompt`: string
- `system`: optional string
- `model`: optional string
- `temperature`: optional number
- `max_tokens`: optional number
- `tags`: optional object

### Structured Params

- `schema`: JSON Schema object (supported subset documented in `schema-compat.md`)

## Stream Event Types

- `token`
- `partial_structured`
- `usage`
- `done`
- `error`

## Versioning

`initialize` returns:
- `protocol_version`: `"1"`
- `capabilities`: object
