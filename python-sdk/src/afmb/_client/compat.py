from __future__ import annotations

import time
import uuid
from typing import Any

from .constants import CompatMode
from ..types import Usage


def _build_compat_tags(mode: CompatMode, incoming: dict[str, Any] | None) -> dict[str, Any]:
    tags: dict[str, Any] = {
        "compat_api": "chat_completions",
        "compat_mode": mode,
    }
    if incoming:
        tags.update(incoming)
    return tags


def _to_chat_completion_response(text: str, model: str, usage: Usage) -> dict[str, Any]:
    completion_id = f"chatcmpl_{uuid.uuid4().hex}"
    created = int(time.time())
    return {
        "id": completion_id,
        "object": "chat.completion",
        "created": created,
        "model": model,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": text},
                "finish_reason": "stop",
            }
        ],
        "usage": {
            "prompt_tokens": usage.prompt_tokens,
            "completion_tokens": usage.completion_tokens,
            "total_tokens": usage.prompt_tokens + usage.completion_tokens,
        },
    }


__all__ = ["_build_compat_tags", "_to_chat_completion_response"]
