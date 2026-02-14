from __future__ import annotations

import importlib
import sys
import types
from collections.abc import AsyncIterator, Iterator
from typing import Any

import pytest

from afmb.types import GenerateResult, StreamEvent, StructuredGenerateResult, Usage


def _load_provider_module() -> Any:
    fake = types.ModuleType("litellm")

    class FakeCustomLLM:
        pass

    def completion(*, model: str, messages: list[dict[str, Any]], mock_response: str, **kwargs: Any) -> dict[str, Any]:
        _ = (kwargs, messages)
        return {
            "id": "chatcmpl_fake",
            "object": "chat.completion",
            "created": 1700000000,
            "model": model,
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": mock_response},
                    "finish_reason": "stop",
                }
            ],
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        }

    async def acompletion(
        *, model: str, messages: list[dict[str, Any]], mock_response: str, **kwargs: Any
    ) -> dict[str, Any]:
        return completion(model=model, messages=messages, mock_response=mock_response, **kwargs)

    fake.CustomLLM = FakeCustomLLM  # type: ignore[attr-defined]
    fake.completion = completion  # type: ignore[attr-defined]
    fake.acompletion = acompletion  # type: ignore[attr-defined]

    sys.modules["litellm"] = fake
    sys.modules.pop("afmb.litellm_provider", None)

    module = importlib.import_module("afmb.litellm_provider")
    return importlib.reload(module)


class StubSyncClient:
    calls: list[tuple[str, dict[str, Any]]] = []
    start_count = 0
    close_count = 0

    def __init__(self, **kwargs: Any) -> None:
        _ = kwargs

    def start(self) -> None:
        type(self).start_count += 1

    def close(self) -> None:
        type(self).close_count += 1

    def __enter__(self) -> "StubSyncClient":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        _ = (exc_type, exc, tb)

    def generate(self, **kwargs: Any) -> GenerateResult:
        self.calls.append(("generate", kwargs))
        return GenerateResult(
            text="native text",
            model=str(kwargs.get("model") or "apple.foundation-models.default"),
            usage=Usage(prompt_tokens=5, completion_tokens=3),
        )

    def generate_structured(self, **kwargs: Any) -> StructuredGenerateResult[dict[str, Any]]:
        self.calls.append(("generate_structured", kwargs))
        schema = kwargs.get("schema")
        obj: dict[str, Any]
        if isinstance(schema, dict) and "answer" in schema.get("properties", {}):
            obj = {"answer": "42"}
        else:
            obj = {"output": "basic text"}
        return StructuredGenerateResult(
            object=obj,
            model=str(kwargs.get("model") or "apple.foundation-models.default"),
            usage=Usage(prompt_tokens=4, completion_tokens=2),
        )

    def stream_generate(self, **kwargs: Any) -> Iterator[StreamEvent]:
        self.calls.append(("stream_generate", kwargs))
        yield StreamEvent(type="token", payload={"text": "hello "})
        yield StreamEvent(type="token", payload={"text": "world"})
        yield StreamEvent(type="done", payload=None)

    def stream_generate_structured(self, **kwargs: Any) -> Iterator[StreamEvent]:
        self.calls.append(("stream_generate_structured", kwargs))
        yield StreamEvent(type="partial_structured", payload={"output": "structured"})
        yield StreamEvent(type="done", payload=None)


class StubAsyncClient:
    calls: list[tuple[str, dict[str, Any]]] = []

    def __init__(self, **kwargs: Any) -> None:
        _ = kwargs

    async def __aenter__(self) -> "StubAsyncClient":
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        _ = (exc_type, exc, tb)

    async def generate(self, **kwargs: Any) -> GenerateResult:
        self.calls.append(("generate", kwargs))
        return GenerateResult(
            text="native text async",
            model=str(kwargs.get("model") or "apple.foundation-models.default"),
            usage=Usage(prompt_tokens=6, completion_tokens=2),
        )

    async def generate_structured(self, **kwargs: Any) -> StructuredGenerateResult[dict[str, Any]]:
        self.calls.append(("generate_structured", kwargs))
        return StructuredGenerateResult(
            object={"answer": "42"},
            model=str(kwargs.get("model") or "apple.foundation-models.default"),
            usage=Usage(prompt_tokens=7, completion_tokens=1),
        )

    async def stream_generate(self, **kwargs: Any) -> AsyncIterator[StreamEvent]:
        self.calls.append(("stream_generate", kwargs))
        yield StreamEvent(type="token", payload={"text": "hello "})
        yield StreamEvent(type="done", payload=None)

    async def stream_generate_structured(self, **kwargs: Any) -> AsyncIterator[StreamEvent]:
        self.calls.append(("stream_generate_structured", kwargs))
        yield StreamEvent(type="partial_structured", payload={"answer": "42"})
        yield StreamEvent(type="done", payload=None)


def test_completion_basic_mode_strips_provider_prefix(monkeypatch: pytest.MonkeyPatch) -> None:
    provider_module = _load_provider_module()
    StubSyncClient.calls = []
    StubSyncClient.start_count = 0
    StubSyncClient.close_count = 0
    monkeypatch.setattr(provider_module, "AFMBSyncClient", StubSyncClient)

    provider = provider_module.AFMBLiteLLM(provider_name="afmb")
    response = provider.completion(
        model="afmb/apple.foundation-models.default",
        messages=[{"role": "user", "content": "Say hi"}],
        optional_params={"afmb_mode": "basic"},
    )

    assert response["choices"][0]["message"]["content"] == "basic text"
    assert response["model"] == "apple.foundation-models.default"
    assert StubSyncClient.calls[0][0] == "generate_structured"
    assert StubSyncClient.calls[0][1]["model"] == "apple.foundation-models.default"


def test_completion_maps_json_schema_response_format(monkeypatch: pytest.MonkeyPatch) -> None:
    provider_module = _load_provider_module()
    StubSyncClient.calls = []
    StubSyncClient.start_count = 0
    StubSyncClient.close_count = 0
    monkeypatch.setattr(provider_module, "AFMBSyncClient", StubSyncClient)

    provider = provider_module.AFMBLiteLLM(provider_name="afmb")
    response = provider.completion(
        model="afmb/apple.foundation-models.default",
        messages=[{"role": "user", "content": "Return answer"}],
        optional_params={
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "answer_schema",
                    "schema": {
                        "type": "object",
                        "properties": {"answer": {"type": "string"}},
                        "required": ["answer"],
                    },
                },
            }
        },
    )

    assert response["choices"][0]["message"]["content"] == '{"answer":"42"}'
    assert StubSyncClient.calls[0][0] == "generate_structured"
    assert StubSyncClient.calls[0][1]["schema"]["required"] == ["answer"]


def test_streaming_native_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    provider_module = _load_provider_module()
    StubSyncClient.calls = []
    StubSyncClient.start_count = 0
    StubSyncClient.close_count = 0
    monkeypatch.setattr(provider_module, "AFMBSyncClient", StubSyncClient)

    provider = provider_module.AFMBLiteLLM(provider_name="afmb")
    chunks = list(
        provider.streaming(
            model="afmb/apple.foundation-models.default",
            messages=[{"role": "user", "content": "Stream hi"}],
            optional_params={"afmb_mode": "native"},
        )
    )

    assert chunks[0]["text"] == "hello "
    assert chunks[1]["text"] == "world"
    assert chunks[-1]["is_finished"] is True
    assert chunks[-1]["finish_reason"] == "stop"
    assert StubSyncClient.calls[0][0] == "stream_generate"


@pytest.mark.asyncio
async def test_async_completion_uses_structured_for_schema(monkeypatch: pytest.MonkeyPatch) -> None:
    provider_module = _load_provider_module()
    StubAsyncClient.calls = []
    monkeypatch.setattr(provider_module, "AFMBClient", StubAsyncClient)

    provider = provider_module.AFMBLiteLLM(provider_name="afmb")
    response = await provider.acompletion(
        model="afmb/apple.foundation-models.default",
        messages=[{"role": "user", "content": "Return answer"}],
        optional_params={
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "answer_schema",
                    "schema": {
                        "type": "object",
                        "properties": {"answer": {"type": "string"}},
                        "required": ["answer"],
                    },
                },
            }
        },
    )

    assert response["choices"][0]["message"]["content"] == '{"answer":"42"}'
    assert StubAsyncClient.calls[0][0] == "generate_structured"


def test_register_litellm_provider_sets_global_map() -> None:
    provider_module = _load_provider_module()
    entry = provider_module.register_litellm_provider(provider_name="afmb")

    assert entry["provider"] == "afmb"
    assert provider_module.litellm.custom_provider_map[-1]["provider"] == "afmb"


def test_sync_client_is_reused_between_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    provider_module = _load_provider_module()
    StubSyncClient.calls = []
    StubSyncClient.start_count = 0
    StubSyncClient.close_count = 0
    monkeypatch.setattr(provider_module, "AFMBSyncClient", StubSyncClient)

    provider = provider_module.AFMBLiteLLM(provider_name="afmb")
    provider.completion(
        model="afmb/apple.foundation-models.default",
        messages=[{"role": "user", "content": "first"}],
        optional_params={"afmb_mode": "native"},
    )
    provider.completion(
        model="afmb/apple.foundation-models.default",
        messages=[{"role": "user", "content": "second"}],
        optional_params={"afmb_mode": "native"},
    )
    provider.close()

    assert StubSyncClient.start_count == 1
    assert StubSyncClient.close_count == 1
