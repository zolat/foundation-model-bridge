#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

import litellm
from afmb.litellm_provider import register_litellm_provider


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="AFMB + LiteLLM custom provider demo")
    parser.add_argument(
        "--model",
        default="apple.foundation-models.default",
        help="Foundation model name without provider prefix.",
    )
    parser.add_argument(
        "--mode",
        choices=("basic", "native"),
        default="basic",
        help="AFMB compatibility mode for non-schema requests.",
    )
    parser.add_argument("--stream", action="store_true", help="Use LiteLLM streaming API.")
    parser.add_argument(
        "--schema",
        action="store_true",
        help="Request structured output with response_format json_schema.",
    )
    parser.add_argument(
        "--prompt",
        default="Give me one sentence about on-device language models and elephants.",
        help="User message content.",
    )
    parser.add_argument(
        "--worker-path",
        default=None,
        help="Absolute path to afmb-worker binary. Overrides AFMB_WORKER_PATH for this run.",
    )
    return parser.parse_args()


def _build_response_format(enable_schema: bool) -> dict[str, Any] | None:
    if not enable_schema:
        return None
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "answer_schema",
            "schema": {
                "type": "object",
                "properties": {
                    "summary": {"type": "string"},
                    "confidence": {"type": "number"},
                },
                "required": ["summary", "confidence"],
            },
        },
    }


def _is_worker_executable(path: Path) -> bool:
    if not path.is_file():
        return False
    if ".dSYM" in path.parts:
        return False
    return os.access(path, os.X_OK)


def _auto_detect_worker_path(repo_root: Path) -> Path | None:
    preferred = [
        repo_root / "bridge-swift/.build/arm64-apple-macosx/release/afmb-worker",
        repo_root / "bridge-swift/.build/arm64-apple-macosx/debug/afmb-worker",
        repo_root / "bridge-swift/.build/release/afmb-worker",
    ]
    for path in preferred:
        if _is_worker_executable(path):
            return path

    candidates = sorted((repo_root / "bridge-swift/.build").glob("**/afmb-worker"))
    for path in candidates:
        if _is_worker_executable(path):
            return path
    return None


def _resolve_worker_cmd(worker_path_arg: str | None) -> list[str] | None:
    if worker_path_arg:
        path = Path(worker_path_arg).expanduser().resolve()
        if _is_worker_executable(path):
            return [str(path)]
        raise SystemExit(
            "Invalid --worker-path. It must point to the executable afmb-worker (not .dSYM).\n"
            "Try: find bridge-swift/.build -type f -name afmb-worker -perm -111 | head -n 1"
        )

    env_path = os.environ.get("AFMB_WORKER_PATH")
    if env_path:
        path = Path(env_path).expanduser().resolve()
        if _is_worker_executable(path):
            return [str(path)]

    repo_root = Path(__file__).resolve().parents[1]
    detected = _auto_detect_worker_path(repo_root)
    if detected is not None:
        return [str(detected)]
    return None


def main() -> int:
    args = _parse_args()

    worker_cmd = _resolve_worker_cmd(args.worker_path)
    register_litellm_provider(provider_name="afmb", worker_cmd=worker_cmd)
    model_name = f"afmb/{args.model}"
    response_format = _build_response_format(args.schema)

    request_kwargs: dict[str, Any] = {
        "model": model_name,
        "messages": [{"role": "user", "content": args.prompt}],
        "custom_llm_provider": "afmb",
        "afmb_mode": args.mode,
    }
    if response_format is not None:
        request_kwargs["response_format"] = response_format

    if args.stream:
        stream = litellm.completion(stream=True, **request_kwargs)
        for chunk in stream:
            text = chunk.get("text", "")
            if text:
                sys.stdout.write(text)
                sys.stdout.flush()
        sys.stdout.write("\n")
        return 0

    response = litellm.completion(**request_kwargs)
    content = response["choices"][0]["message"]["content"]
    if args.schema:
        try:
            print(json.dumps(json.loads(content), indent=2))
        except json.JSONDecodeError:
            print(content)
    else:
        print(content)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
