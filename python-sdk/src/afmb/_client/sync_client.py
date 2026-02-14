from __future__ import annotations

import asyncio
import threading
from collections.abc import Iterator
from concurrent.futures import Future
from typing import Any

from ..types import GenerateResult, StreamEvent, StructuredGenerateResult
from .async_client import AFMBClient
from .constants import CompatMode
from .sync_chat_namespace import _SyncChatNamespace


class AFMBSyncClient:
    """Thread-backed synchronous wrapper around :class:`AFMBClient`."""

    def __init__(
        self,
        worker_cmd: list[str] | None = None,
        timeout_seconds: float = 120.0,
        debug: bool | None = None,
        default_model: str | None = None,
        default_compat_mode: CompatMode = "basic",
        queue_enabled: bool = True,
        max_concurrent_requests: int = 1,
        max_queue_size: int = 100,
        queue_timeout_seconds: float | None = None,
    ) -> None:
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
        self._client = AFMBClient(
            worker_cmd=worker_cmd,
            timeout_seconds=timeout_seconds,
            debug=debug,
            default_model=default_model,
            default_compat_mode=default_compat_mode,
            queue_enabled=queue_enabled,
            max_concurrent_requests=max_concurrent_requests,
            max_queue_size=max_queue_size,
            queue_timeout_seconds=queue_timeout_seconds,
        )
        self.chat = _SyncChatNamespace(self)

    def __enter__(self) -> "AFMBSyncClient":
        self.start()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def start(self) -> None:
        """Start the underlying async client."""
        self._run(self._client.start())

    def close(self) -> None:
        """Close the underlying async client and stop the worker loop thread."""
        try:
            self._run(self._client.close())
        finally:
            self._loop.call_soon_threadsafe(self._loop.stop)
            self._thread.join(timeout=2)

    def initialize(self) -> dict[str, Any]:
        """Initialize the worker session and return capability metadata."""
        return self._run(self._client.initialize())

    def list_models(self) -> list[dict[str, Any]]:
        """Return available Foundation Models reported by the worker."""
        return self._run(self._client.list_models())

    def generate(self, **kwargs: Any) -> GenerateResult:
        """Generate text from a prompt."""
        return self._run(self._client.generate(**kwargs))

    def generate_structured(self, **kwargs: Any) -> StructuredGenerateResult[Any]:
        """Generate a schema-constrained object from a prompt."""
        return self._run(self._client.generate_structured(**kwargs))

    def stream_generate(self, **kwargs: Any) -> Iterator[StreamEvent]:
        """Yield streaming text generation events."""
        async_gen = self._client.stream_generate(**kwargs)
        while True:
            try:
                yield self._run(async_gen.__anext__())
            except StopAsyncIteration:
                break

    def stream_generate_structured(self, **kwargs: Any) -> Iterator[StreamEvent]:
        """Yield streaming structured generation events."""
        async_gen = self._client.stream_generate_structured(**kwargs)
        while True:
            try:
                yield self._run(async_gen.__anext__())
            except StopAsyncIteration:
                break

    def chat_completions_create(
        self,
        *,
        messages: list[dict[str, Any]],
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        afmb_mode: CompatMode | None = None,
        tags: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Create an OpenAI-style chat completion response."""
        return self._run(
            self._client.chat_completions_create(
                messages=messages,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
                afmb_mode=afmb_mode,
                tags=tags,
            )
        )

    def chat_completions_stream(
        self,
        *,
        messages: list[dict[str, Any]],
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        afmb_mode: CompatMode | None = None,
        tags: dict[str, Any] | None = None,
    ) -> Iterator[dict[str, Any]]:
        """Yield OpenAI-style streaming chat completion chunks."""
        async_gen = self._client.chat_completions_stream(
            messages=messages,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            afmb_mode=afmb_mode,
            tags=tags,
        )
        while True:
            try:
                yield self._run(async_gen.__anext__())
            except StopAsyncIteration:
                break

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._loop.run_forever()

    def _run(self, coro: Any) -> Any:
        future: Future[Any] = asyncio.run_coroutine_threadsafe(coro, self._loop)
        return future.result()
