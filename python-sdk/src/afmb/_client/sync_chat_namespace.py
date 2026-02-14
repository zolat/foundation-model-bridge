from __future__ import annotations

from typing import TYPE_CHECKING

from .sync_completions_namespace import _SyncCompletionsNamespace

if TYPE_CHECKING:
    from .sync_client import AFMBSyncClient


class _SyncChatNamespace:
    def __init__(self, client: "AFMBSyncClient") -> None:
        self.completions = _SyncCompletionsNamespace(client)
