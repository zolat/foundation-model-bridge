from afmb.client import (
    _build_compat_tags,
    _messages_to_prompt_and_system,
    _to_chat_completion_response,
)
from afmb.types import Usage


def test_messages_to_prompt_and_system() -> None:
    system, prompt = _messages_to_prompt_and_system(
        [
            {"role": "system", "content": "You are concise."},
            {"role": "user", "content": "Explain vectors."},
            {
                "role": "assistant",
                "content": [{"type": "text", "text": "Vectors are embeddings."}],
            },
        ]
    )
    assert system == "You are concise."
    assert "user: Explain vectors." in prompt
    assert "assistant: Vectors are embeddings." in prompt


def test_to_chat_completion_response_shape() -> None:
    response = _to_chat_completion_response(
        text="Hello!",
        model="apple.foundation-models.default",
        usage=Usage(prompt_tokens=3, completion_tokens=2),
    )
    assert response["object"] == "chat.completion"
    assert response["choices"][0]["message"]["content"] == "Hello!"
    assert response["usage"]["total_tokens"] == 5


def test_build_compat_tags() -> None:
    tags = _build_compat_tags("basic", {"tenant": "acme"})
    assert tags["compat_api"] == "chat_completions"
    assert tags["compat_mode"] == "basic"
    assert tags["tenant"] == "acme"
