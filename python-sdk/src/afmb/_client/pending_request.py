from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any

from ..types import StreamEvent


@dataclass(slots=True)
class _PendingRequest:
    future: asyncio.Future[dict[str, Any]]
    stream_queue: asyncio.Queue[StreamEvent] | None
