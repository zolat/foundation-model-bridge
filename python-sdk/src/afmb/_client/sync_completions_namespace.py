from __future__ import annotations

from collections.abc import Iterator
from typing import TYPE_CHECKING, Any

from .constants import CompatMode

if TYPE_CHECKING:
    from .sync_client import AFMBSyncClient


class _SyncCompletionsNamespace:
    def __init__(self, client: "AFMBSyncClient") -> None:
        self._client = client

    def create(
        self,
        *,
        messages: list[dict[str, Any]],
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        stream: bool = False,
        afmb_mode: CompatMode = "basic",
        tags: dict[str, Any] | None = None,
    ) -> dict[str, Any] | Iterator[dict[str, Any]]:
        if stream:
            return self._client.chat_completions_stream(
                messages=messages,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
                afmb_mode=afmb_mode,
                tags=tags,
            )

        return self._client.chat_completions_create(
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
    ) -> Iterator[dict[str, Any]]:
        return self._client.chat_completions_stream(
            messages=messages,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            afmb_mode=afmb_mode,
            tags=tags,
        )
