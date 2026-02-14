from __future__ import annotations

from collections.abc import AsyncIterator
from typing import TYPE_CHECKING, Any

from .constants import CompatMode

if TYPE_CHECKING:
    from .async_client import AFMBClient


class _AsyncCompletionsNamespace:
    def __init__(self, client: "AFMBClient") -> None:
        self._client = client

    async def create(
        self,
        *,
        messages: list[dict[str, Any]],
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        stream: bool = False,
        afmb_mode: CompatMode = "basic",
        tags: dict[str, Any] | None = None,
    ) -> dict[str, Any] | AsyncIterator[dict[str, Any]]:
        if stream:
            return self._client.chat_completions_stream(
                messages=messages,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
                afmb_mode=afmb_mode,
                tags=tags,
            )

        return await self._client.chat_completions_create(
            messages=messages,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            afmb_mode=afmb_mode,
            tags=tags,
        )

    def stream(
        self,
        *,
        messages: list[dict[str, Any]],
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        afmb_mode: CompatMode = "basic",
        tags: dict[str, Any] | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        return self._client.chat_completions_stream(
            messages=messages,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            afmb_mode=afmb_mode,
            tags=tags,
        )
