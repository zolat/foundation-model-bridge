from __future__ import annotations

from enum import StrEnum
from typing import Any


class KnownTag(StrEnum):
    USE_CASE = "use_case"
    TENANT = "tenant"
    TRACE_ID = "trace_id"
    EXPERIMENT = "experiment"


def with_tag(tags: dict[str, Any] | None, tag: KnownTag | str, value: Any) -> dict[str, Any]:
    """Return a new tag dictionary with one key/value added or replaced."""
    merged = dict(tags or {})
    merged[str(tag)] = value
    return merged
