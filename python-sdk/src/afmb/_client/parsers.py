from __future__ import annotations

from typing import Any

from ..types import GenerateResult, Usage


def _parse_generate_result(result: dict[str, Any]) -> GenerateResult:
    return GenerateResult(
        text=str(result.get("text", "")),
        model=str(result.get("model", "")),
        usage=_parse_usage(result.get("usage")),
        tags=result.get("tags") if isinstance(result.get("tags"), dict) else None,
    )


def _parse_usage(data: Any) -> Usage:
    if isinstance(data, dict):
        prompt = int(data.get("prompt_tokens", 0))
        completion = int(data.get("completion_tokens", 0))
        return Usage(prompt_tokens=prompt, completion_tokens=completion)
    return Usage(prompt_tokens=0, completion_tokens=0)


def _compact(data: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in data.items() if v is not None}


__all__ = ["_parse_generate_result", "_parse_usage", "_compact"]
