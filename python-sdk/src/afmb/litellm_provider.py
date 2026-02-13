from __future__ import annotations

import contextlib
import json
from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass
from typing import Any, Literal

from .client import (
    _BASIC_COMPLETION_SCHEMA,
    _build_compat_tags,
    _messages_to_prompt_and_system,
    AFMBClient,
    AFMBSyncClient,
)
from .errors import AFMBError
from .types import Usage

CompatMode = Literal["basic", "native"]

try:
    import litellm  # type: ignore
    from litellm import CustomLLM  # type: ignore
except Exception:  # pragma: no cover - exercised in runtime environments without litellm
    litellm = None

    class CustomLLM:  # type: ignore[no-redef]
        pass


@dataclass(slots=True)
class _RequestOptions:
    model: str | None
    mode: CompatMode
    temperature: float | None
    max_tokens: int | None
    tags: dict[str, Any] | None
    response_schema: dict[str, Any] | None


class AFMBLiteLLM(CustomLLM):
    """LiteLLM CustomLLM provider backed by the AFMB SDK."""

    def __init__(
        self,
        *,
        provider_name: str = "afmb",
        worker_cmd: list[str] | None = None,
        timeout_seconds: float = 120.0,
        debug: bool | None = None,
        default_model: str | None = None,
        default_compat_mode: CompatMode = "basic",
    ) -> None:
        if litellm is None:
            raise RuntimeError(
                "litellm is not installed. Install it with `pip install litellm` to use AFMBLiteLLM."
            )
        self.provider_name = provider_name
        self._worker_cmd = worker_cmd
        self._timeout_seconds = timeout_seconds
        self._debug = debug
        self._default_model = default_model
        self._default_compat_mode = default_compat_mode

    def completion(  # type: ignore[override]
        self,
        model: str,
        messages: list[dict[str, Any]],
        api_base: str | None = None,
        custom_prompt_dict: dict[str, Any] | None = None,
        model_response: Any | None = None,
        print_verbose: Any | None = None,
        encoding: Any | None = None,
        api_key: str | None = None,
        logging_obj: Any | None = None,
        optional_params: dict[str, Any] | None = None,
        litellm_params: dict[str, Any] | None = None,
        logger_fn: Any | None = None,
        timeout: float | None = None,
        client: Any | None = None,
        **kwargs: Any,
    ) -> Any:
        _ = (
            api_base,
            custom_prompt_dict,
            model_response,
            print_verbose,
            encoding,
            api_key,
            logging_obj,
            litellm_params,
            logger_fn,
            timeout,
            client,
        )
        options = self._resolve_options(model=model, optional_params=optional_params, kwargs=kwargs)
        text, model_name, usage = self._run_sync(messages=messages, options=options)
        return self._build_model_response(text=text, model_name=model_name, usage=usage)

    async def acompletion(  # type: ignore[override]
        self,
        model: str,
        messages: list[dict[str, Any]],
        api_base: str | None = None,
        custom_prompt_dict: dict[str, Any] | None = None,
        model_response: Any | None = None,
        print_verbose: Any | None = None,
        encoding: Any | None = None,
        api_key: str | None = None,
        logging_obj: Any | None = None,
        optional_params: dict[str, Any] | None = None,
        litellm_params: dict[str, Any] | None = None,
        logger_fn: Any | None = None,
        timeout: float | None = None,
        client: Any | None = None,
        **kwargs: Any,
    ) -> Any:
        _ = (
            api_base,
            custom_prompt_dict,
            model_response,
            print_verbose,
            encoding,
            api_key,
            logging_obj,
            litellm_params,
            logger_fn,
            timeout,
            client,
        )
        options = self._resolve_options(model=model, optional_params=optional_params, kwargs=kwargs)
        text, model_name, usage = await self._run_async(messages=messages, options=options)
        return await self._build_model_response_async(text=text, model_name=model_name, usage=usage)

    def streaming(  # type: ignore[override]
        self,
        model: str,
        messages: list[dict[str, Any]],
        api_base: str | None = None,
        custom_prompt_dict: dict[str, Any] | None = None,
        model_response: Any | None = None,
        print_verbose: Any | None = None,
        encoding: Any | None = None,
        api_key: str | None = None,
        logging_obj: Any | None = None,
        optional_params: dict[str, Any] | None = None,
        litellm_params: dict[str, Any] | None = None,
        logger_fn: Any | None = None,
        timeout: float | None = None,
        client: Any | None = None,
        **kwargs: Any,
    ) -> Iterator[dict[str, Any]]:
        _ = (
            api_base,
            custom_prompt_dict,
            model_response,
            print_verbose,
            encoding,
            api_key,
            logging_obj,
            litellm_params,
            logger_fn,
            timeout,
            client,
        )
        options = self._resolve_options(model=model, optional_params=optional_params, kwargs=kwargs)
        with AFMBSyncClient(
            worker_cmd=self._worker_cmd,
            timeout_seconds=self._timeout_seconds,
            debug=self._debug,
            default_model=self._default_model,
            default_compat_mode=self._default_compat_mode,
        ) as afmb:
            for text in _sync_text_stream(afmb=afmb, messages=messages, options=options):
                if text:
                    yield _to_litellm_stream_chunk(text=text, finished=False)
            yield _to_litellm_stream_chunk(text="", finished=True)

    async def astreaming(  # type: ignore[override]
        self,
        model: str,
        messages: list[dict[str, Any]],
        api_base: str | None = None,
        custom_prompt_dict: dict[str, Any] | None = None,
        model_response: Any | None = None,
        print_verbose: Any | None = None,
        encoding: Any | None = None,
        api_key: str | None = None,
        logging_obj: Any | None = None,
        optional_params: dict[str, Any] | None = None,
        litellm_params: dict[str, Any] | None = None,
        logger_fn: Any | None = None,
        timeout: float | None = None,
        client: Any | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[dict[str, Any]]:
        _ = (
            api_base,
            custom_prompt_dict,
            model_response,
            print_verbose,
            encoding,
            api_key,
            logging_obj,
            litellm_params,
            logger_fn,
            timeout,
            client,
        )
        options = self._resolve_options(model=model, optional_params=optional_params, kwargs=kwargs)
        async with AFMBClient(
            worker_cmd=self._worker_cmd,
            timeout_seconds=self._timeout_seconds,
            debug=self._debug,
            default_model=self._default_model,
            default_compat_mode=self._default_compat_mode,
        ) as afmb:
            async for text in _async_text_stream(afmb=afmb, messages=messages, options=options):
                if text:
                    yield _to_litellm_stream_chunk(text=text, finished=False)
            yield _to_litellm_stream_chunk(text="", finished=True)

    def _resolve_options(
        self,
        *,
        model: str | None,
        optional_params: dict[str, Any] | None,
        kwargs: dict[str, Any],
    ) -> _RequestOptions:
        params = optional_params if isinstance(optional_params, dict) else {}
        nested_params = params.get("optional_params")
        nested = nested_params if isinstance(nested_params, dict) else {}

        response_format = kwargs.get("response_format")
        if response_format is None:
            response_format = params.get("response_format")
        if response_format is None:
            response_format = nested.get("response_format")

        response_schema = _extract_json_schema(response_format)

        requested_mode = kwargs.get("afmb_mode")
        if requested_mode is None:
            requested_mode = params.get("afmb_mode")
        if requested_mode is None:
            requested_mode = nested.get("afmb_mode")
        mode: CompatMode = (
            "native" if requested_mode == "native" else "basic" if requested_mode == "basic" else self._default_compat_mode
        )
        if response_schema is not None:
            mode = "native"

        metadata = kwargs.get("metadata")
        if metadata is None:
            metadata = params.get("metadata")
        if metadata is None:
            metadata = nested.get("metadata")
        tags = metadata if isinstance(metadata, dict) else None

        temperature = kwargs.get("temperature")
        if temperature is None:
            temperature = params.get("temperature")
        if temperature is None:
            temperature = nested.get("temperature")

        max_tokens = kwargs.get("max_tokens")
        if max_tokens is None:
            max_tokens = params.get("max_tokens")
        if max_tokens is None:
            max_tokens = nested.get("max_tokens")

        return _RequestOptions(
            model=_strip_provider_prefix(model=model, provider_name=self.provider_name)
            or self._default_model,
            mode=mode,
            temperature=float(temperature) if isinstance(temperature, (float, int)) else None,
            max_tokens=int(max_tokens) if isinstance(max_tokens, int) else None,
            tags=tags,
            response_schema=response_schema,
        )

    def _run_sync(
        self, *, messages: list[dict[str, Any]], options: _RequestOptions
    ) -> tuple[str, str, Usage]:
        with AFMBSyncClient(
            worker_cmd=self._worker_cmd,
            timeout_seconds=self._timeout_seconds,
            debug=self._debug,
            default_model=self._default_model,
            default_compat_mode=self._default_compat_mode,
        ) as afmb:
            return _sync_completion(afmb=afmb, messages=messages, options=options)

    async def _run_async(
        self, *, messages: list[dict[str, Any]], options: _RequestOptions
    ) -> tuple[str, str, Usage]:
        async with AFMBClient(
            worker_cmd=self._worker_cmd,
            timeout_seconds=self._timeout_seconds,
            debug=self._debug,
            default_model=self._default_model,
            default_compat_mode=self._default_compat_mode,
        ) as afmb:
            return await _async_completion(afmb=afmb, messages=messages, options=options)

    def _build_model_response(self, *, text: str, model_name: str, usage: Usage) -> Any:
        assert litellm is not None
        response = litellm.completion(
            model="gpt-3.5-turbo",
            messages=[{"role": "user", "content": "afmb bridge"}],
            mock_response=text,
        )
        _patch_litellm_response(response=response, model_name=model_name, usage=usage)
        return response

    async def _build_model_response_async(self, *, text: str, model_name: str, usage: Usage) -> Any:
        assert litellm is not None
        response = await litellm.acompletion(
            model="gpt-3.5-turbo",
            messages=[{"role": "user", "content": "afmb bridge"}],
            mock_response=text,
        )
        _patch_litellm_response(response=response, model_name=model_name, usage=usage)
        return response


def make_litellm_custom_provider(
    *,
    provider_name: str = "afmb",
    worker_cmd: list[str] | None = None,
    timeout_seconds: float = 120.0,
    debug: bool | None = None,
    default_model: str | None = None,
    default_compat_mode: CompatMode = "basic",
) -> tuple[str, AFMBLiteLLM]:
    """Create an AFMB LiteLLM custom provider tuple for `custom_provider_map`."""
    provider = AFMBLiteLLM(
        provider_name=provider_name,
        worker_cmd=worker_cmd,
        timeout_seconds=timeout_seconds,
        debug=debug,
        default_model=default_model,
        default_compat_mode=default_compat_mode,
    )
    return provider_name, provider


def make_litellm_custom_provider_entry(
    *,
    provider_name: str = "afmb",
    worker_cmd: list[str] | None = None,
    timeout_seconds: float = 120.0,
    debug: bool | None = None,
    default_model: str | None = None,
    default_compat_mode: CompatMode = "basic",
) -> dict[str, Any]:
    """Create a `custom_provider_map` entry for LiteLLM."""
    provider, handler = make_litellm_custom_provider(
        provider_name=provider_name,
        worker_cmd=worker_cmd,
        timeout_seconds=timeout_seconds,
        debug=debug,
        default_model=default_model,
        default_compat_mode=default_compat_mode,
    )
    return {"provider": provider, "custom_handler": handler}


def register_litellm_provider(
    *,
    provider_name: str = "afmb",
    worker_cmd: list[str] | None = None,
    timeout_seconds: float = 120.0,
    debug: bool | None = None,
    default_model: str | None = None,
    default_compat_mode: CompatMode = "basic",
) -> dict[str, Any]:
    """Register AFMB on `litellm.custom_provider_map` and return the registered entry."""
    if litellm is None:
        raise RuntimeError(
            "litellm is not installed. Install it with `pip install litellm` to use register_litellm_provider."
        )

    entry = make_litellm_custom_provider_entry(
        provider_name=provider_name,
        worker_cmd=worker_cmd,
        timeout_seconds=timeout_seconds,
        debug=debug,
        default_model=default_model,
        default_compat_mode=default_compat_mode,
    )

    provider_map = list(getattr(litellm, "custom_provider_map", []) or [])
    provider_map = [item for item in provider_map if item.get("provider") != provider_name]
    provider_map.append(entry)
    litellm.custom_provider_map = provider_map
    return entry


def _sync_completion(
    *, afmb: AFMBSyncClient, messages: list[dict[str, Any]], options: _RequestOptions
) -> tuple[str, str, Usage]:
    system, prompt = _messages_to_prompt_and_system(messages)
    if not prompt:
        raise AFMBError("INVALID_REQUEST", "messages must include textual user/assistant content")

    tags = _build_compat_tags(mode=options.mode, incoming=options.tags)
    if options.response_schema is not None:
        result = afmb.generate_structured(
            prompt=prompt,
            system=system,
            model=options.model,
            temperature=options.temperature,
            max_tokens=options.max_tokens,
            tags=tags,
            schema=options.response_schema,
        )
        text = json.dumps(result.object, separators=(",", ":"))
        return text, result.model, result.usage

    if options.mode == "native":
        result = afmb.generate(
            prompt=prompt,
            system=system,
            model=options.model,
            temperature=options.temperature,
            max_tokens=options.max_tokens,
            tags=tags,
        )
        return result.text, result.model, result.usage

    basic = afmb.generate_structured(
        prompt=prompt,
        system=system,
        model=options.model,
        temperature=options.temperature,
        max_tokens=options.max_tokens,
        tags=tags,
        schema=_BASIC_COMPLETION_SCHEMA,
    )
    output = ""
    if isinstance(basic.object, dict):
        output = str(basic.object.get("output", ""))
    return output, basic.model, basic.usage


async def _async_completion(
    *, afmb: AFMBClient, messages: list[dict[str, Any]], options: _RequestOptions
) -> tuple[str, str, Usage]:
    system, prompt = _messages_to_prompt_and_system(messages)
    if not prompt:
        raise AFMBError("INVALID_REQUEST", "messages must include textual user/assistant content")

    tags = _build_compat_tags(mode=options.mode, incoming=options.tags)
    if options.response_schema is not None:
        result = await afmb.generate_structured(
            prompt=prompt,
            system=system,
            model=options.model,
            temperature=options.temperature,
            max_tokens=options.max_tokens,
            tags=tags,
            schema=options.response_schema,
        )
        text = json.dumps(result.object, separators=(",", ":"))
        return text, result.model, result.usage

    if options.mode == "native":
        result = await afmb.generate(
            prompt=prompt,
            system=system,
            model=options.model,
            temperature=options.temperature,
            max_tokens=options.max_tokens,
            tags=tags,
        )
        return result.text, result.model, result.usage

    basic = await afmb.generate_structured(
        prompt=prompt,
        system=system,
        model=options.model,
        temperature=options.temperature,
        max_tokens=options.max_tokens,
        tags=tags,
        schema=_BASIC_COMPLETION_SCHEMA,
    )
    output = ""
    if isinstance(basic.object, dict):
        output = str(basic.object.get("output", ""))
    return output, basic.model, basic.usage


def _sync_text_stream(
    *, afmb: AFMBSyncClient, messages: list[dict[str, Any]], options: _RequestOptions
) -> Iterator[str]:
    system, prompt = _messages_to_prompt_and_system(messages)
    if not prompt:
        raise AFMBError("INVALID_REQUEST", "messages must include textual user/assistant content")
    tags = _build_compat_tags(mode=options.mode, incoming=options.tags)

    if options.response_schema is not None:
        for event in afmb.stream_generate_structured(
            prompt=prompt,
            system=system,
            model=options.model,
            temperature=options.temperature,
            max_tokens=options.max_tokens,
            tags=tags,
            schema=options.response_schema,
        ):
            if event.type == "partial_structured" and event.payload:
                yield json.dumps(event.payload, separators=(",", ":"))
            if event.type in ("done", "error"):
                break
        return

    if options.mode == "native":
        for event in afmb.stream_generate(
            prompt=prompt,
            system=system,
            model=options.model,
            temperature=options.temperature,
            max_tokens=options.max_tokens,
            tags=tags,
        ):
            if event.type == "token" and event.payload:
                yield str(event.payload.get("text", ""))
            if event.type in ("done", "error"):
                break
        return

    for event in afmb.stream_generate_structured(
        prompt=prompt,
        system=system,
        model=options.model,
        temperature=options.temperature,
        max_tokens=options.max_tokens,
        tags=tags,
        schema=_BASIC_COMPLETION_SCHEMA,
    ):
        if event.type == "partial_structured" and event.payload:
            yield str(event.payload.get("output", ""))
        if event.type in ("done", "error"):
            break


async def _async_text_stream(
    *, afmb: AFMBClient, messages: list[dict[str, Any]], options: _RequestOptions
) -> AsyncIterator[str]:
    system, prompt = _messages_to_prompt_and_system(messages)
    if not prompt:
        raise AFMBError("INVALID_REQUEST", "messages must include textual user/assistant content")
    tags = _build_compat_tags(mode=options.mode, incoming=options.tags)

    if options.response_schema is not None:
        async for event in afmb.stream_generate_structured(
            prompt=prompt,
            system=system,
            model=options.model,
            temperature=options.temperature,
            max_tokens=options.max_tokens,
            tags=tags,
            schema=options.response_schema,
        ):
            if event.type == "partial_structured" and event.payload:
                yield json.dumps(event.payload, separators=(",", ":"))
            if event.type in ("done", "error"):
                break
        return

    if options.mode == "native":
        async for event in afmb.stream_generate(
            prompt=prompt,
            system=system,
            model=options.model,
            temperature=options.temperature,
            max_tokens=options.max_tokens,
            tags=tags,
        ):
            if event.type == "token" and event.payload:
                yield str(event.payload.get("text", ""))
            if event.type in ("done", "error"):
                break
        return

    async for event in afmb.stream_generate_structured(
        prompt=prompt,
        system=system,
        model=options.model,
        temperature=options.temperature,
        max_tokens=options.max_tokens,
        tags=tags,
        schema=_BASIC_COMPLETION_SCHEMA,
    ):
        if event.type == "partial_structured" and event.payload:
            yield str(event.payload.get("output", ""))
        if event.type in ("done", "error"):
            break


def _strip_provider_prefix(model: str | None, provider_name: str) -> str | None:
    if not model:
        return None
    value = str(model).strip()
    if not value:
        return None
    prefix = f"{provider_name}/"
    if value.startswith(prefix):
        return value[len(prefix) :].strip() or None
    return value


def _extract_json_schema(response_format: Any) -> dict[str, Any] | None:
    if not isinstance(response_format, dict):
        return None
    if response_format.get("type") != "json_schema":
        return None
    json_schema = response_format.get("json_schema")
    if not isinstance(json_schema, dict):
        return None
    schema = json_schema.get("schema")
    return schema if isinstance(schema, dict) else None


def _to_litellm_stream_chunk(*, text: str, finished: bool) -> dict[str, Any]:
    finish_reason = "stop" if finished else None
    usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    return {
        "text": text,
        "is_finished": finished,
        "finish_reason": finish_reason,
        "index": 0,
        "tool_use": None,
        "usage": usage,
    }


def _patch_litellm_response(*, response: Any, model_name: str, usage: Usage) -> None:
    usage_dict = {
        "prompt_tokens": usage.prompt_tokens,
        "completion_tokens": usage.completion_tokens,
        "total_tokens": usage.prompt_tokens + usage.completion_tokens,
    }

    if isinstance(response, dict):
        response["model"] = model_name
        response["usage"] = usage_dict
        return

    with contextlib.suppress(Exception):
        response.model = model_name

    payload = getattr(response, "usage", None)
    if isinstance(payload, dict):
        payload.update(usage_dict)
        return

    with contextlib.suppress(Exception):
        if payload is None:
            response.usage = usage_dict
            return
        payload.prompt_tokens = usage.prompt_tokens
        payload.completion_tokens = usage.completion_tokens
        payload.total_tokens = usage.prompt_tokens + usage.completion_tokens
