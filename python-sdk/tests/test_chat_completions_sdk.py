from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

import pytest

from afmb.client import AFMBClient
from afmb.types import GenerateResult, StreamEvent, StructuredGenerateResult, Usage


class StubClient(AFMBClient):
    async def start(self) -> None:
        return

    async def generate(self, **kwargs: Any) -> GenerateResult:  # type: ignore[override]
        return GenerateResult(
            text="native text",
            model="apple.foundation-models.default",
            usage=Usage(prompt_tokens=3, completion_tokens=2),
        )

    async def generate_structured(self, **kwargs: Any) -> StructuredGenerateResult[dict[str, Any]]:  # type: ignore[override]
        return StructuredGenerateResult(
            object={"output": "basic text"},
            model="apple.foundation-models.default",
            usage=Usage(prompt_tokens=4, completion_tokens=1),
        )

    async def stream_generate(self, **kwargs: Any) -> AsyncIterator[StreamEvent]:  # type: ignore[override]
        yield StreamEvent(type="token", payload={"text": "hello "})
        yield StreamEvent(type="token", payload={"text": "world"})
        yield StreamEvent(type="done", payload=None)

    async def stream_generate_structured(self, **kwargs: Any) -> AsyncIterator[StreamEvent]:  # type: ignore[override]
        yield StreamEvent(type="partial_structured", payload={"output": "structured output"})
        yield StreamEvent(type="done", payload=None)


@pytest.mark.asyncio
async def test_chat_completions_create_basic() -> None:
    client = StubClient()
    result = await client.chat_completions_create(messages=[{"role": "user", "content": "Say hi"}])

    assert result["object"] == "chat.completion"
    assert result["choices"][0]["message"]["content"] == "basic text"


@pytest.mark.asyncio
async def test_chat_completions_stream_native() -> None:
    client = StubClient()
    stream = client.chat_completions_stream(
        messages=[{"role": "user", "content": "Say hi"}],
        afmb_mode="native",
    )

    chunks = []
    async for chunk in stream:
        chunks.append(chunk)

    assert chunks[0]["choices"][0]["delta"]["role"] == "assistant"
    assert chunks[1]["choices"][0]["delta"]["content"] == "hello "
    assert chunks[-1]["choices"][0]["finish_reason"] == "stop"
