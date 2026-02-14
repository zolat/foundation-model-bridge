from __future__ import annotations

from typing import Any, Literal

CompatMode = Literal["basic", "native"]

_BASIC_COMPLETION_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "output": {
            "type": "string",
            "description": "Generated output goes here.",
        }
    },
    "required": ["output"],
}

__all__ = ["CompatMode", "_BASIC_COMPLETION_SCHEMA"]
