from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .usage import Usage


@dataclass(slots=True)
class GenerateResult:
    text: str
    model: str
    usage: Usage
    tags: dict[str, Any] | None = None
