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
