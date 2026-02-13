# afmb (Python SDK)

Python client for Apple Foundation Model Bridge.

## Install

```bash
pip install afmb
```

## Usage

```python
from afmb import AFMBClient

async with AFMBClient() as client:
    result = await client.generate(prompt="Summarize this text")
    print(result.text)
```

Set `AFMB_WORKER_PATH` if `afmb-worker` is not on your `PATH`.

OpenAI-style SDK usage:

```python
from afmb import AFMBSyncClient

with AFMBSyncClient(default_model="apple.foundation-models.default") as client:
    completion = client.chat.completions.create(
        messages=[{"role": "user", "content": "Say hello in one sentence."}],
        afmb_mode="basic",  # default
    )
    print(completion["choices"][0]["message"]["content"])
```

## LiteLLM custom provider

Install optional deps:

```bash
pip install "afmb[litellm]"
```

Register AFMB as a LiteLLM provider:

```python
import litellm
from afmb.litellm_provider import register_litellm_provider

register_litellm_provider(provider_name="afmb")

response = litellm.completion(
    model="afmb/apple.foundation-models.default",
    custom_llm_provider="afmb",
    messages=[{"role": "user", "content": "Say hello in one sentence."}],
    afmb_mode="basic",
)
print(response["choices"][0]["message"]["content"])
```

Note: on LiteLLM `1.81.x`, custom providers are discovered from the global
`litellm.custom_provider_map` (set by `register_litellm_provider(...)`), not a per-call `custom_provider_map` kwarg.

Structured output works through LiteLLM `response_format`:

```python
response = litellm.completion(
    model="afmb/apple.foundation-models.default",
    custom_llm_provider="afmb",
    messages=[{"role": "user", "content": "Return JSON."}],
    response_format={
        "type": "json_schema",
        "json_schema": {
            "name": "answer_schema",
            "schema": {
                "type": "object",
                "properties": {"answer": {"type": "string"}},
                "required": ["answer"],
            },
        },
    },
)
```
