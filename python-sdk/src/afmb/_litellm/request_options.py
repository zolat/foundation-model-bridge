from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..client import CompatMode


@dataclass(slots=True)
class RequestOptions:
    model: str | None
    mode: CompatMode
    temperature: float | None
    max_tokens: int | None
    tags: dict[str, Any] | None
    response_schema: dict[str, Any] | None
