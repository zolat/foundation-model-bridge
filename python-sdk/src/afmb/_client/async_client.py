from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any, TypeVar

from pydantic import BaseModel

from ..errors import AFMBError, BridgeStartupError, error_from_payload
from ..schema import parse_structured_output, schema_to_json_schema
from ..types import GenerateResult, StreamEvent, StructuredGenerateResult
from .async_chat_namespace import _AsyncChatNamespace
from .compat import _build_compat_tags, _to_chat_completion_response
from .constants import CompatMode, _BASIC_COMPLETION_SCHEMA
from .content import _messages_to_prompt_and_system
from .parsers import _compact, _parse_generate_result, _parse_usage
from .pending_request import _PendingRequest

T = TypeVar("T", bound=BaseModel)
_LOG = logging.getLogger("afmb")


class AFMBClient:
    """Async Python client for the Apple Foundation Model Bridge worker."""

    def __init__(
        self,
        worker_cmd: list[str] | None = None,
        timeout_seconds: float = 120.0,
        debug: bool | None = None,
        default_model: str | None = None,
        default_compat_mode: CompatMode = "basic",
        queue_enabled: bool = True,
        max_concurrent_requests: int = 1,
        max_queue_size: int = 100,
        queue_timeout_seconds: float | None = None,
    ) -> None:
        self._worker_cmd = worker_cmd or [os.environ.get("AFMB_WORKER_PATH", "afmb-worker")]
        self._timeout_seconds = timeout_seconds
        self._debug = bool(debug) if debug is not None else os.environ.get("AFMB_DEBUG") == "1"
        self._default_model = default_model
        self._default_compat_mode = default_compat_mode
        self._queue_enabled = queue_enabled
        self._max_concurrent_requests = max(1, max_concurrent_requests)
        self._max_queue_size = max(1, max_queue_size)
        self._queue_timeout_seconds = queue_timeout_seconds

        self._process: asyncio.subprocess.Process | None = None
        self._reader_task: asyncio.Task[None] | None = None
        self._stderr_task: asyncio.Task[None] | None = None
        self._request_counter = 0
        self._lock = asyncio.Lock()
        self._pending: dict[str, _PendingRequest] = {}
        self._queue_semaphore = asyncio.Semaphore(self._max_concurrent_requests)
        self._queue_state_lock = asyncio.Lock()
        self._queue_running = 0
        self._queue_waiting = 0
        self.chat = _AsyncChatNamespace(self)

        if self._debug:
            logging.basicConfig(level=logging.DEBUG)

    async def __aenter__(self) -> "AFMBClient":
        await self.start()
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        await self.close()

    async def start(self) -> None:
        """Start the worker process and initialize the bridge session."""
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
        """Gracefully shut down the worker process and release resources."""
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
        """Initialize the worker session and return capability metadata."""
        return await self._request("initialize", {})

    async def list_models(self) -> list[dict[str, Any]]:
        """Return available Foundation Models reported by the worker."""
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
        """Generate text from a prompt using the selected Foundation Model."""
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
        """Generate a schema-constrained object from a prompt."""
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
        """Stream incremental text generation events."""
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
        """Stream incremental structured generation events."""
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

    async def chat_completions_create(
        self,
        *,
        messages: list[dict[str, Any]],
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        afmb_mode: CompatMode | None = None,
        tags: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Create an OpenAI-style chat completion response."""
        system, prompt = _messages_to_prompt_and_system(messages)
        if not prompt:
            raise AFMBError("INVALID_REQUEST", "messages must include textual user/assistant content")

        mode = afmb_mode or self._default_compat_mode
        resolved_model = model or self._default_model
        compat_tags = _build_compat_tags(mode=mode, incoming=tags)

        if mode == "basic":
            result = await self.generate_structured(
                prompt=prompt,
                system=system,
                model=resolved_model,
                temperature=temperature,
                max_tokens=max_tokens,
                tags=compat_tags,
                schema=_BASIC_COMPLETION_SCHEMA,
            )
            text = ""
            if isinstance(result.object, dict):
                text = str(result.object.get("output", ""))
            model_name = result.model
            usage = result.usage
        else:
            result = await self.generate(
                prompt=prompt,
                system=system,
                model=resolved_model,
                temperature=temperature,
                max_tokens=max_tokens,
                tags=compat_tags,
            )
            text = result.text
            model_name = result.model
            usage = result.usage

        return _to_chat_completion_response(text=text, model=model_name, usage=usage)

    async def chat_completions_stream(
        self,
        *,
        messages: list[dict[str, Any]],
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        afmb_mode: CompatMode | None = None,
        tags: dict[str, Any] | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        """Stream OpenAI-style chat completion chunks."""
        system, prompt = _messages_to_prompt_and_system(messages)
        if not prompt:
            raise AFMBError("INVALID_REQUEST", "messages must include textual user/assistant content")

        mode = afmb_mode or self._default_compat_mode
        resolved_model = model or self._default_model
        compat_tags = _build_compat_tags(mode=mode, incoming=tags)

        completion_id = f"chatcmpl_{uuid.uuid4().hex}"
        created = int(time.time())
        stream_model = resolved_model or "apple.foundation-models.default"

        yield {
            "id": completion_id,
            "object": "chat.completion.chunk",
            "created": created,
            "model": stream_model,
            "choices": [{"index": 0, "delta": {"role": "assistant"}, "finish_reason": None}],
        }

        if mode == "basic":
            async for event in self.stream_generate_structured(
                prompt=prompt,
                system=system,
                model=resolved_model,
                temperature=temperature,
                max_tokens=max_tokens,
                tags=compat_tags,
                schema=_BASIC_COMPLETION_SCHEMA,
            ):
                if event.type == "partial_structured" and event.payload:
                    text = str(event.payload.get("output", ""))
                    if text:
                        yield {
                            "id": completion_id,
                            "object": "chat.completion.chunk",
                            "created": created,
                            "model": stream_model,
                            "choices": [
                                {"index": 0, "delta": {"content": text}, "finish_reason": None}
                            ],
                        }
                elif event.type == "done":
                    break
        else:
            async for event in self.stream_generate(
                prompt=prompt,
                system=system,
                model=resolved_model,
                temperature=temperature,
                max_tokens=max_tokens,
                tags=compat_tags,
            ):
                if event.type == "token" and event.payload:
                    text = str(event.payload.get("text", ""))
                    if text:
                        yield {
                            "id": completion_id,
                            "object": "chat.completion.chunk",
                            "created": created,
                            "model": stream_model,
                            "choices": [
                                {"index": 0, "delta": {"content": text}, "finish_reason": None}
                            ],
                        }
                elif event.type == "done":
                    break

        yield {
            "id": completion_id,
            "object": "chat.completion.chunk",
            "created": created,
            "model": stream_model,
            "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
        }

    async def shutdown(self) -> None:
        """Request worker shutdown over the bridge protocol."""
        await self._request("shutdown", {})

    async def _request(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        async with self._request_slot():
            request_id, future = await self._send_request(method, params, stream_queue=None)
            try:
                return await asyncio.wait_for(future, timeout=self._timeout_seconds)
            finally:
                self._pending.pop(request_id, None)

    async def _stream_request(self, method: str, params: dict[str, Any]) -> AsyncIterator[StreamEvent]:
        async with self._request_slot():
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

    @asynccontextmanager
    async def _request_slot(self) -> AsyncIterator[None]:
        if not self._queue_enabled:
            yield
            return

        async with self._queue_state_lock:
            queued_total = self._queue_running + self._queue_waiting
            if queued_total >= self._max_queue_size:
                raise AFMBError(
                    "QUEUE_FULL",
                    f"Request queue is full ({queued_total}/{self._max_queue_size})",
                    retryable=True,
                )
            self._queue_waiting += 1

        acquired = False
        try:
            if self._queue_timeout_seconds is None:
                await self._queue_semaphore.acquire()
            else:
                await asyncio.wait_for(
                    self._queue_semaphore.acquire(),
                    timeout=self._queue_timeout_seconds,
                )
            acquired = True
        except asyncio.TimeoutError as exc:
            raise AFMBError(
                "QUEUE_TIMEOUT",
                f"Timed out waiting for request slot after {self._queue_timeout_seconds} seconds",
                retryable=True,
            ) from exc
        finally:
            async with self._queue_state_lock:
                self._queue_waiting = max(0, self._queue_waiting - 1)
                if acquired:
                    self._queue_running += 1

        try:
            yield
        finally:
            async with self._queue_state_lock:
                self._queue_running = max(0, self._queue_running - 1)
            self._queue_semaphore.release()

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
