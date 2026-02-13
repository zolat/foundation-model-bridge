# SDK Parity Matrix (v1)

| Capability | Python | TypeScript |
|---|---|---|
| Initialize worker | ✅ `initialize()` | ✅ `initialize()` |
| List models | ✅ `list_models()` | ✅ `listModels()` |
| Generate text | ✅ `generate()` | ✅ `generate()` |
| Structured generation | ✅ `generate_structured()` (Pydantic/JSON Schema) | ✅ `generateStructured()` (Zod/JSON Schema) |
| Streaming text | ✅ `stream_generate()` | ✅ `streamGenerate()` |
| Streaming structured | ✅ `stream_generate_structured()` | ✅ `streamGenerateStructured()` |
| Typed errors | ✅ Python exception hierarchy | ✅ JS error hierarchy |
| Tag helpers | ✅ `KnownTag`, `with_tag()` | ✅ `KnownTag`, `withTag()` |
