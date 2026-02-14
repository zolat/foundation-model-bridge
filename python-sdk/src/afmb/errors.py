from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(slots=True)
class BridgeErrorPayload:
    code: str
    message: str
    retryable: bool = False
    details: dict[str, Any] | None = None


class AFMBError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        retryable: bool = False,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(f"[{code}] {message}")
        self.code = code
        self.message = message
        self.retryable = retryable
        self.details = details or {}


class BridgeStartupError(AFMBError):
    pass


class ProtocolError(AFMBError):
    pass


class ModelUnavailableError(AFMBError):
    pass


class SchemaValidationError(AFMBError):
    pass


class GenerationFailedError(AFMBError):
    pass


class RequestTimeoutError(AFMBError):
    pass


class QueueFullError(AFMBError):
    pass


class QueueTimeoutError(AFMBError):
    pass


_ERROR_MAP = {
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
