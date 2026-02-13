from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import threading
from collections.abc import AsyncIterator, Iterator
from concurrent.futures import Future
from dataclasses import dataclass
from typing import Any, TypeVar

from pydantic import BaseModel

from .errors import AFMBError, BridgeStartupError, error_from_payload
from .schema import parse_structured_output, schema_to_json_schema
from .types import GenerateResult, StreamEvent, StructuredGenerateResult, Usage

T = TypeVar("T", bound=BaseModel)

_LOG = logging.getLogger("afmb")


@dataclass(slots=True)
class _PendingRequest:
    future: asyncio.Future[dict[str, Any]]
    stream_queue: asyncio.Queue[StreamEvent] | None


class AFMBClient:
    def __init__(
        self,
        worker_cmd: list[str] | None = None,
        timeout_seconds: float = 120.0,
        debug: bool | None = None,
    ) -> None:
        self._worker_cmd = worker_cmd or [os.environ.get("AFMB_WORKER_PATH", "afmb-worker")]
        self._timeout_seconds = timeout_seconds
        self._debug = bool(debug) if debug is not None else os.environ.get("AFMB_DEBUG") == "1"

        self._process: asyncio.subprocess.Process | None = None
        self._reader_task: asyncio.Task[None] | None = None
        self._stderr_task: asyncio.Task[None] | None = None
        self._request_counter = 0
        self._lock = asyncio.Lock()
        self._pending: dict[str, _PendingRequest] = {}

        if self._debug:
            logging.basicConfig(level=logging.DEBUG)

    async def __aenter__(self) -> "AFMBClient":
        await self.start()
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        await self.close()

    async def start(self) -> None:
        if self._process is not None:
            return

        self._process = await asyncio.create_subprocess_exec(
            *self._worker_cmd,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        if self._process.stdout is None or self._process.stdin is None:
            raise BridgeStartupError("BRIDGE_STARTUP", "Failed to open worker stdio pipes")

        self._reader_task = asyncio.create_task(self._read_stdout())
        self._stderr_task = asyncio.create_task(self._read_stderr())

        try:
            await self.initialize()
        except Exception:
            await self._terminate_process()
            raise

    async def close(self) -> None:
        if self._process is None:
            return

        with contextlib.suppress(Exception):
            await self.shutdown()

        if self._reader_task:
            self._reader_task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._reader_task

        if self._stderr_task:
            self._stderr_task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._stderr_task

        if self._process.returncode is None:
            self._process.terminate()
            with contextlib.suppress(ProcessLookupError):
                await asyncio.wait_for(self._process.wait(), timeout=2)

        self._process = None

    async def _terminate_process(self) -> None:
        if self._reader_task:
            self._reader_task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._reader_task
            self._reader_task = None

        if self._stderr_task:
            self._stderr_task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._stderr_task
            self._stderr_task = None

        if self._process and self._process.returncode is None:
            self._process.terminate()
            with contextlib.suppress(ProcessLookupError, asyncio.TimeoutError):
                await asyncio.wait_for(self._process.wait(), timeout=2)
        self._process = None

    async def initialize(self) -> dict[str, Any]:
        return await self._request("initialize", {})

    async def list_models(self) -> list[dict[str, Any]]:
        result = await self._request("list_models", {})
        models = result.get("models")
        return models if isinstance(models, list) else []

    async def generate(
        self,
        *,
        prompt: str,
        system: str | None = None,
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        tags: dict[str, Any] | None = None,
    ) -> GenerateResult:
        result = await self._request(
            "generate",
            {
                "prompt": prompt,
                "system": system,
                "model": model,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "tags": tags,
            },
        )
        return _parse_generate_result(result)

    async def generate_structured(
        self,
        *,
        prompt: str,
        schema: type[T] | dict[str, Any],
        system: str | None = None,
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        tags: dict[str, Any] | None = None,
    ) -> StructuredGenerateResult[T] | StructuredGenerateResult[dict[str, Any]]:
        json_schema = schema_to_json_schema(schema)
        result = await self._request(
            "generate_structured",
            {
                "prompt": prompt,
                "system": system,
                "model": model,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "tags": tags,
                "schema": json_schema,
            },
        )
        payload = result.get("object")
        if not isinstance(payload, dict):
            raise AFMBError("PROTOCOL_ERROR", "Structured result.object must be an object")
        parsed = parse_structured_output(payload, schema)
        return StructuredGenerateResult(
            object=parsed,
            model=str(result.get("model", "")),
            usage=_parse_usage(result.get("usage")),
            tags=result.get("tags") if isinstance(result.get("tags"), dict) else None,
        )

    async def stream_generate(
        self,
        *,
        prompt: str,
        system: str | None = None,
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        tags: dict[str, Any] | None = None,
    ) -> AsyncIterator[StreamEvent]:
        params = {
            "prompt": prompt,
            "system": system,
            "model": model,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "tags": tags,
        }
        async for event in self._stream_request("stream_generate", params):
            yield event

    async def stream_generate_structured(
        self,
        *,
        prompt: str,
        schema: type[T] | dict[str, Any],
        system: str | None = None,
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        tags: dict[str, Any] | None = None,
    ) -> AsyncIterator[StreamEvent]:
        json_schema = schema_to_json_schema(schema)
        params = {
            "prompt": prompt,
            "system": system,
            "model": model,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "tags": tags,
            "schema": json_schema,
        }
        async for event in self._stream_request("stream_generate_structured", params):
            yield event

    async def shutdown(self) -> None:
        await self._request("shutdown", {})

    async def _request(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        request_id, future = await self._send_request(method, params, stream_queue=None)
        try:
            return await asyncio.wait_for(future, timeout=self._timeout_seconds)
        finally:
            self._pending.pop(request_id, None)

    async def _stream_request(self, method: str, params: dict[str, Any]) -> AsyncIterator[StreamEvent]:
        queue: asyncio.Queue[StreamEvent] = asyncio.Queue()
        request_id, response_future = await self._send_request(method, params, stream_queue=queue)
        try:
            while True:
                if response_future.done() and queue.empty():
                    break
                event = await asyncio.wait_for(queue.get(), timeout=self._timeout_seconds)
                yield event
                if event.type in ("done", "error"):
                    break
            await asyncio.wait_for(response_future, timeout=self._timeout_seconds)
        finally:
            self._pending.pop(request_id, None)

    async def _send_request(
        self,
        method: str,
        params: dict[str, Any],
        stream_queue: asyncio.Queue[StreamEvent] | None,
    ) -> tuple[str, asyncio.Future[dict[str, Any]]]:
        await self.start()
        assert self._process is not None and self._process.stdin is not None

        async with self._lock:
            self._request_counter += 1
            request_id = f"req_{self._request_counter}"
            future: asyncio.Future[dict[str, Any]] = asyncio.get_running_loop().create_future()
            self._pending[request_id] = _PendingRequest(future=future, stream_queue=stream_queue)

            frame = {
                "jsonrpc": "2.0",
                "id": request_id,
                "method": method,
                "params": _compact(params),
            }
            raw = json.dumps(frame, separators=(",", ":")) + "\n"
            self._process.stdin.write(raw.encode("utf-8"))
            await self._process.stdin.drain()

            if self._debug:
                _LOG.debug("-> %s", raw.strip())

            return request_id, future

    async def _read_stdout(self) -> None:
        assert self._process is not None and self._process.stdout is not None
        while True:
            line = await self._process.stdout.readline()
            if not line:
                break
            raw = line.decode("utf-8").strip()
            if self._debug:
                _LOG.debug("<- %s", raw)
            if not raw:
                continue
            try:
                message = json.loads(raw)
            except json.JSONDecodeError:
                continue
            await self._dispatch_message(message)

    async def _read_stderr(self) -> None:
        assert self._process is not None and self._process.stderr is not None
        while True:
            line = await self._process.stderr.readline()
            if not line:
                break
            if self._debug:
                _LOG.debug("[worker] %s", line.decode("utf-8").rstrip())

    async def _dispatch_message(self, message: dict[str, Any]) -> None:
        if message.get("method") == "stream_event":
            params = message.get("params")
            if not isinstance(params, dict):
                return
            request_id = params.get("request_id")
            event = params.get("event")
            if not isinstance(request_id, str) or not isinstance(event, dict):
                return
            pending = self._pending.get(request_id)
            if pending is None or pending.stream_queue is None:
                return
            event_type = event.get("type")
            if not isinstance(event_type, str):
                return
            payload = event.get("payload")
            await pending.stream_queue.put(
                StreamEvent(type=event_type, payload=payload if isinstance(payload, dict) else None)
            )
            return

        request_id = message.get("id")
        if not isinstance(request_id, str):
            return
        pending = self._pending.get(request_id)
        if pending is None:
            return

        if "error" in message and isinstance(message["error"], dict):
            if not pending.future.done():
                pending.future.set_exception(error_from_payload(message["error"]))
            if pending.stream_queue is not None:
                await pending.stream_queue.put(
                    StreamEvent(type="error", payload={"error": message["error"]})
                )
            return

        if not pending.future.done():
            result = message.get("result")
            if isinstance(result, dict):
                pending.future.set_result(result)
            else:
                pending.future.set_result({})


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


class AFMBSyncClient:
    def __init__(
        self,
        worker_cmd: list[str] | None = None,
        timeout_seconds: float = 120.0,
        debug: bool | None = None,
    ) -> None:
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
        self._client = AFMBClient(
            worker_cmd=worker_cmd,
            timeout_seconds=timeout_seconds,
            debug=debug,
        )

    def __enter__(self) -> "AFMBSyncClient":
        self.start()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def start(self) -> None:
        self._run(self._client.start())

    def close(self) -> None:
        try:
            self._run(self._client.close())
        finally:
            self._loop.call_soon_threadsafe(self._loop.stop)
            self._thread.join(timeout=2)

    def initialize(self) -> dict[str, Any]:
        return self._run(self._client.initialize())

    def list_models(self) -> list[dict[str, Any]]:
        return self._run(self._client.list_models())

    def generate(self, **kwargs: Any) -> GenerateResult:
        return self._run(self._client.generate(**kwargs))

    def generate_structured(self, **kwargs: Any) -> StructuredGenerateResult[Any]:
        return self._run(self._client.generate_structured(**kwargs))

    def stream_generate(self, **kwargs: Any) -> Iterator[StreamEvent]:
        async_gen = self._client.stream_generate(**kwargs)
        while True:
            try:
                yield self._run(async_gen.__anext__())
            except StopAsyncIteration:
                break

    def stream_generate_structured(self, **kwargs: Any) -> Iterator[StreamEvent]:
        async_gen = self._client.stream_generate_structured(**kwargs)
        while True:
            try:
                yield self._run(async_gen.__anext__())
            except StopAsyncIteration:
                break

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._loop.run_forever()

    def _run(self, coro: Any) -> Any:
        future: Future[Any] = asyncio.run_coroutine_threadsafe(coro, self._loop)
        return future.result()
