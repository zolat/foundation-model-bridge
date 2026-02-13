#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

# Allow running from repo without pip install by importing python-sdk/src.
REPO_ROOT = Path(__file__).resolve().parents[1]
SDK_SRC = REPO_ROOT / "python-sdk" / "src"
if SDK_SRC.exists():
    sys.path.insert(0, str(SDK_SRC))

from afmb import AFMBSyncClient
from afmb.errors import AFMBError

try:
    from pydantic import BaseModel
except ModuleNotFoundError:
    BaseModel = None  # type: ignore[assignment]


if BaseModel is not None:
    class DemoExtraction(BaseModel):
        summary: str
        sentiment: str
        topics: list[str]
else:
    DemoExtraction = None


def default_worker_path() -> str:
    env_path = os.environ.get("AFMB_WORKER_PATH")
    if env_path:
        return env_path

    local_debug = REPO_ROOT / "bridge-swift" / ".build" / "debug" / "afmb-worker"
    if local_debug.exists():
        return str(local_debug)

    local_release = REPO_ROOT / "bridge-swift" / ".build" / "release" / "afmb-worker"
    if local_release.exists():
        return str(local_release)

    return "afmb-worker"


def print_error(exc: Exception) -> None:
    if isinstance(exc, AFMBError):
        print(f"error: [{exc.code}] {exc.message}")
        return
    print(f"error: {exc}")


def do_probe(client: AFMBSyncClient) -> None:
    models = client.list_models()
    print("models:")
    for model in models:
        print(f"  - {model.get('id')} ({model.get('display_name')})")


def do_generate(client: AFMBSyncClient, prompt: str) -> None:
    result = client.generate(prompt=prompt)
    print("\nresponse:")
    print(result.text)


def do_stream(client: AFMBSyncClient, prompt: str) -> None:
    print("\nstream:")
    for event in client.stream_generate(prompt=prompt):
        if event.type == "token" and event.payload:
            text = event.payload.get("text", "")
            print(text, end="", flush=True)
    print("\n")


def do_structured(client: AFMBSyncClient, prompt: str) -> None:
    if DemoExtraction is None:
        raise RuntimeError(
            "pydantic is required for structured mode. Install dependencies with: "
            "cd python-sdk && python3 -m pip install -e '.[dev]'"
        )
    result = client.generate_structured(prompt=prompt, schema=DemoExtraction)
    print("\nstructured response:")
    print(result.object.model_dump_json(indent=2))


def do_chat_completion(client: AFMBSyncClient, prompt: str, mode: str) -> None:
    result = client.chat.completions.create(
        messages=[{"role": "user", "content": prompt}],
        afmb_mode=mode,
    )
    if isinstance(result, dict):
        print("\nchat.completion:")
        print(result["choices"][0]["message"]["content"])


def run_repl(client: AFMBSyncClient) -> None:
    print("AFMB demo REPL")
    print("Commands: models | gen <prompt> | stream <prompt> | struct <prompt> | chat <prompt> | help | quit")

    while True:
        try:
            raw = input("afmb> ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nbye")
            break

        if not raw:
            continue
        if raw in {"quit", "exit", "q"}:
            print("bye")
            break
        if raw == "help":
            print("models | gen <prompt> | stream <prompt> | struct <prompt> | chat <prompt> | quit")
            continue
        if raw == "models":
            try:
                do_probe(client)
            except Exception as exc:
                print_error(exc)
            continue

        command, _, remainder = raw.partition(" ")
        prompt = remainder.strip()
        if command in {"gen", "stream", "struct", "chat"} and not prompt:
            print("error: prompt is required")
            continue

        try:
            if command == "gen":
                do_generate(client, prompt)
            elif command == "stream":
                do_stream(client, prompt)
            elif command == "struct":
                do_structured(client, prompt)
            elif command == "chat":
                do_chat_completion(client, prompt, "basic")
            else:
                print("error: unknown command (use help)")
        except Exception as exc:
            print_error(exc)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="AFMB demo script")
    parser.add_argument(
        "mode",
        nargs="?",
        default="repl",
        choices=["repl", "probe", "generate", "stream", "structured", "chat"],
        help="Demo mode",
    )
    parser.add_argument("--prompt", default="Summarize this text in one sentence.")
    parser.add_argument(
        "--compat-mode",
        default="basic",
        choices=["basic", "native"],
        help="Compatibility mode for chat completion demo",
    )
    parser.add_argument("--worker", default=default_worker_path(), help="Path to afmb-worker binary")
    parser.add_argument("--debug", action="store_true", help="Enable AFMB debug logs")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    try:
        with AFMBSyncClient(worker_cmd=[args.worker], debug=args.debug) as client:
            if args.mode == "probe":
                do_probe(client)
            elif args.mode == "generate":
                do_generate(client, args.prompt)
            elif args.mode == "stream":
                do_stream(client, args.prompt)
            elif args.mode == "structured":
                do_structured(client, args.prompt)
            elif args.mode == "chat":
                do_chat_completion(client, args.prompt, args.compat_mode)
            else:
                run_repl(client)
        return 0
    except Exception as exc:
        print_error(exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
