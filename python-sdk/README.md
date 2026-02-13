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
