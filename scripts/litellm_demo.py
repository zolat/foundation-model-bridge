#!/usr/bin/env python3
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import re
import sys
import time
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
    parser.add_argument(
        "--concurrent",
        type=int,
        default=1,
        help="Number of concurrent LiteLLM completion calls to run.",
    )
    parser.add_argument(
        "--requests",
        type=int,
        default=1,
        help="Total completion calls to execute (for concurrent mode).",
    )
    parser.add_argument(
        "--queue-enabled",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Enable/disable AFMB SDK queue in LiteLLM provider.",
    )
    parser.add_argument(
        "--max-concurrent-requests",
        type=int,
        default=1,
        help="AFMB SDK queue concurrency limit used by LiteLLM provider.",
    )
    parser.add_argument(
        "--max-queue-size",
        type=int,
        default=100,
        help="AFMB SDK queue max in-flight+waiting request capacity.",
    )
    parser.add_argument(
        "--queue-timeout-seconds",
        type=float,
        default=None,
        help="Optional AFMB queue wait timeout before failing with QUEUE_TIMEOUT.",
    )
    parser.add_argument(
        "--summary-only",
        action="store_true",
        help="Print compact error summaries instead of full exception payloads.",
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


def _single_completion(request_kwargs: dict[str, Any]) -> str:
    response = litellm.completion(**request_kwargs)
    return str(response["choices"][0]["message"]["content"])


def _error_code_and_message(exc: Exception) -> tuple[str, str]:
    text = str(exc).strip()
    match = re.search(r"\[([A-Z_]+)\]\s*([^\n]+)", text)
    if match:
        return match.group(1), match.group(2).strip()
    first_line = text.splitlines()[0] if text else repr(exc)
    return "UNKNOWN", first_line


def main() -> int:
    args = _parse_args()

    if args.summary_only:
        setattr(litellm, "suppress_debug_info", True)

    if args.concurrent < 1:
        raise SystemExit("--concurrent must be >= 1")
    if args.requests < 1:
        raise SystemExit("--requests must be >= 1")
    if args.stream and args.concurrent > 1:
        raise SystemExit("--stream cannot be combined with --concurrent > 1")
    if args.stream and args.requests > 1:
        raise SystemExit("--stream cannot be combined with --requests > 1")

    worker_cmd = _resolve_worker_cmd(args.worker_path)
    register_litellm_provider(
        provider_name="afmb",
        worker_cmd=worker_cmd,
        queue_enabled=args.queue_enabled,
        max_concurrent_requests=args.max_concurrent_requests,
        max_queue_size=args.max_queue_size,
        queue_timeout_seconds=args.queue_timeout_seconds,
    )
    model_name = f"afmb/{args.model}"
    response_format = _build_response_format(args.schema)

    base_kwargs: dict[str, Any] = {
        "model": model_name,
        "custom_llm_provider": "afmb",
        "afmb_mode": args.mode,
    }
    if response_format is not None:
        base_kwargs["response_format"] = response_format

    if args.concurrent > 1 or args.requests > 1:
        started = time.perf_counter()
        successes = 0
        failures = 0
        error_counts: dict[str, int] = {}

        def _task_payload(index: int) -> dict[str, Any]:
            kwargs = dict(base_kwargs)
            kwargs["messages"] = [{"role": "user", "content": f"{args.prompt} (request {index})"}]
            return kwargs

        with concurrent.futures.ThreadPoolExecutor(max_workers=args.concurrent) as pool:
            futures = [
                pool.submit(_single_completion, _task_payload(index))
                for index in range(1, args.requests + 1)
            ]
            for index, future in enumerate(futures, start=1):
                try:
                    content = future.result()
                    successes += 1
                    print(f"[ok {index}] {content}")
                except Exception as exc:
                    failures += 1
                    code, message = _error_code_and_message(exc)
                    error_counts[code] = error_counts.get(code, 0) + 1
                    if args.summary_only:
                        print(f"[err {index}] [{code}] {message}")
                    else:
                        print(f"[err {index}] {exc}")

        elapsed = time.perf_counter() - started
        print(
            f"done: requests={args.requests} concurrent={args.concurrent} "
            f"successes={successes} failures={failures} elapsed_s={elapsed:.2f}"
        )
        if error_counts:
            summary = ", ".join(f"{code}={count}" for code, count in sorted(error_counts.items()))
            print(f"errors_by_code: {summary}")
        return 0 if failures == 0 else 1

    request_kwargs = dict(base_kwargs)
    request_kwargs["messages"] = [{"role": "user", "content": args.prompt}]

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
