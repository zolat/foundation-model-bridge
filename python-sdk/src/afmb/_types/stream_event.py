from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

StreamEventType = Literal["token", "partial_structured", "usage", "done", "error"]


@dataclass(slots=True)
class StreamEvent:
    type: StreamEventType
    payload: dict[str, Any] | None
