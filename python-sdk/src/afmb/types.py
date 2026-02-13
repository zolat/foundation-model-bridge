from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Generic, Literal, TypeVar

T = TypeVar("T")


@dataclass(slots=True)
class Usage:
    prompt_tokens: int
    completion_tokens: int


@dataclass(slots=True)
class GenerateResult:
    text: str
    model: str
    usage: Usage
    tags: dict[str, Any] | None = None


@dataclass(slots=True)
class StructuredGenerateResult(Generic[T]):
    object: T
    model: str
    usage: Usage
    tags: dict[str, Any] | None = None


StreamEventType = Literal["token", "partial_structured", "usage", "done", "error"]


@dataclass(slots=True)
class StreamEvent:
    type: StreamEventType
    payload: dict[str, Any] | None
