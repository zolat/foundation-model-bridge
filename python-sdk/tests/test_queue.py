from __future__ import annotations

import asyncio
from typing import Any

import pytest

from afmb.client import AFMBClient
from afmb.errors import AFMBError


class QueuedStubClient(AFMBClient):
    def __init__(self, *args: Any, delay: float = 0.05, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._delay = delay
        self._stub_counter = 0

    async def start(self) -> None:
        return

    async def _send_request(  # type: ignore[override]
        self,
        method: str,
        params: dict[str, Any],
        stream_queue: asyncio.Queue[Any] | None,
    ) -> tuple[str, asyncio.Future[dict[str, Any]]]:
        _ = (method, params, stream_queue)
        self._stub_counter += 1
        request_id = f"req_{self._stub_counter}"
        future: asyncio.Future[dict[str, Any]] = asyncio.get_running_loop().create_future()

        async def _complete() -> None:
            await asyncio.sleep(self._delay)
            if not future.done():
                future.set_result(
                    {
                        "text": "ok",
                        "model": "apple.foundation-models.default",
                        "usage": {"prompt_tokens": 1, "completion_tokens": 1},
                    }
                )

        asyncio.create_task(_complete())
        return request_id, future


@pytest.mark.asyncio
async def test_queue_full_raises() -> None:
    client = QueuedStubClient(
        queue_enabled=True,
        max_concurrent_requests=1,
        max_queue_size=2,
        queue_timeout_seconds=1.0,
        delay=0.1,
    )

    tasks = [
        asyncio.create_task(client.generate(prompt="one")),
        asyncio.create_task(client.generate(prompt="two")),
        asyncio.create_task(client.generate(prompt="three")),
    ]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    assert not isinstance(results[0], Exception)
    assert not isinstance(results[1], Exception)
    assert isinstance(results[2], AFMBError)
    assert results[2].code == "QUEUE_FULL"


@pytest.mark.asyncio
async def test_queue_timeout_raises() -> None:
    client = QueuedStubClient(
        queue_enabled=True,
        max_concurrent_requests=1,
        max_queue_size=2,
        queue_timeout_seconds=0.01,
        delay=0.1,
    )

    tasks = [
        asyncio.create_task(client.generate(prompt="one")),
        asyncio.create_task(client.generate(prompt="two")),
    ]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    assert not isinstance(results[0], Exception)
    assert isinstance(results[1], AFMBError)
    assert results[1].code == "QUEUE_TIMEOUT"
