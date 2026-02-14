from __future__ import annotations

from typing import TYPE_CHECKING

from .async_completions_namespace import _AsyncCompletionsNamespace

if TYPE_CHECKING:
    from .async_client import AFMBClient


class _AsyncChatNamespace:
    def __init__(self, client: "AFMBClient") -> None:
        self.completions = _AsyncCompletionsNamespace(client)
