from __future__ import annotations

from typing import Any


def _content_to_text(content: Any) -> str:
    if isinstance(content, str):
        return content

    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if not isinstance(item, dict):
                continue
            if item.get("type") == "text" and isinstance(item.get("text"), str):
                parts.append(item["text"])
        return "\n".join(parts)

    return ""


def _messages_to_prompt_and_system(messages: list[dict[str, Any]]) -> tuple[str | None, str]:
    system_lines: list[str] = []
    prompt_lines: list[str] = []

    for message in messages:
        role = str(message.get("role", "user"))
        text = _content_to_text(message.get("content"))
        if not text:
            continue
        if role == "system":
            system_lines.append(text)
        else:
            prompt_lines.append(f"{role}: {text}")

    system = "\n".join(system_lines).strip() or None
    prompt = "\n".join(prompt_lines).strip()
    return system, prompt


__all__ = ["_content_to_text", "_messages_to_prompt_and_system"]
