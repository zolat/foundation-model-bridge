# Structured Output Schema Compatibility (v1)

Supported JSON Schema subset:
- `type`
- `properties`
- `required`
- `items`
- `enum`
- `const`
- `description`
- `minimum`, `maximum`
- `minLength`, `maxLength`

Normalization support:
- metadata keys like `$schema`, `title`, `default`, `examples`, `format`, `additionalProperties` are ignored
- local `$ref` references to `#/$defs/...` and `#/definitions/...` are resolved
- nullable unions in `type: [X, \"null\"]` and `anyOf`/`oneOf` with a single non-null branch are collapsed

Unsupported semantic keywords still fail fast with `SCHEMA_UNSUPPORTED_KEYWORD`.

No silent fallback from structured generation to plain text is allowed.
