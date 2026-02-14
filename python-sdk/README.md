# afmb (Python SDK)

Python client for Apple Foundation Model Bridge.

## Install

```bash
pip install afmb
```

For local development:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev,litellm]"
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

Structured output (recommended with Pydantic for strict typing/validation):

```python
from pydantic import BaseModel
from afmb import AFMBSyncClient

class Contact(BaseModel):
    name: str
    age: int

with AFMBSyncClient() as client:
    result = client.generate_structured(
        prompt="Return a contact object.",
        schema=Contact,
    )
    # result.object is a validated Contact instance
    print(result.object.name, result.object.age)
```

If you pass a raw JSON Schema dict, the result is returned as a plain `dict` without client-side type
coercion. Prefer Pydantic models when you need strict runtime guarantees in Python.

Queue/backpressure controls (enabled by default):

```python
from afmb import AFMBSyncClient

with AFMBSyncClient(
    max_concurrent_requests=1,
    max_queue_size=100,
    queue_timeout_seconds=5.0,  # optional
    queue_enabled=True,         # set False to bypass client queueing
) as client:
    ...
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

Note: tested with LiteLLM `1.81.11`. On LiteLLM `1.81.x`, custom providers are discovered from the global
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

Run the bundled demo:

```bash
cd ..
export AFMB_WORKER_PATH="$(find bridge-swift/.build -type f -name afmb-worker -perm -111 | grep -v '.dSYM/' | head -n 1)"
PYTHONPATH=python-sdk/src python scripts/litellm_demo.py --mode native
PYTHONPATH=python-sdk/src python scripts/litellm_demo.py --schema --mode native
```

Queue stress demo (concurrent LiteLLM calls sharing one AFMB client queue):

```bash
PYTHONPATH=python-sdk/src python scripts/litellm_demo.py \
  --mode native \
  --concurrent 4 \
  --requests 8 \
  --max-concurrent-requests 1 \
  --max-queue-size 4 \
  --queue-timeout-seconds 1.0
```
