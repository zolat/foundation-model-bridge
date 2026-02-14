from __future__ import annotations

from typing import Any

from .afmb_error import AFMBError
from .generation_failed_error import GenerationFailedError
from .model_unavailable_error import ModelUnavailableError
from .protocol_error import ProtocolError
from .queue_full_error import QueueFullError
from .queue_timeout_error import QueueTimeoutError
from .request_timeout_error import RequestTimeoutError
from .schema_validation_error import SchemaValidationError

_ERROR_MAP: dict[str, type[AFMBError]] = {
    "MODEL_UNAVAILABLE": ModelUnavailableError,
    "SCHEMA_INVALID": SchemaValidationError,
    "SCHEMA_UNSUPPORTED_KEYWORD": SchemaValidationError,
    "GENERATION_FAILED": GenerationFailedError,
    "TIMEOUT": RequestTimeoutError,
    "QUEUE_FULL": QueueFullError,
    "QUEUE_TIMEOUT": QueueTimeoutError,
    "INVALID_REQUEST": ProtocolError,
    "METHOD_NOT_FOUND": ProtocolError,
    "INTERNAL_ERROR": ProtocolError,
}


def error_from_payload(payload: dict[str, Any]) -> AFMBError:
    code = str(payload.get("code", "INTERNAL_ERROR"))
    message = str(payload.get("message", "Unknown bridge error"))
    retryable = bool(payload.get("retryable", False))
    details = payload.get("details") if isinstance(payload.get("details"), dict) else None
    exc_type = _ERROR_MAP.get(code, AFMBError)
    return exc_type(code=code, message=message, retryable=retryable, details=details)
