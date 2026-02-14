from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Generic, TypeVar

from .usage import Usage

T = TypeVar("T")


@dataclass(slots=True)
class StructuredGenerateResult(Generic[T]):
    object: T
    model: str
    usage: Usage
    tags: dict[str, Any] | None = None
