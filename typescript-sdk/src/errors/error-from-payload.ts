import { AFMBError } from "./afmb-error";
import { GenerationFailedError } from "./generation-failed-error";
import { ModelUnavailableError } from "./model-unavailable-error";
import { ProtocolError } from "./protocol-error";
import { QueueFullError } from "./queue-full-error";
import { QueueTimeoutError } from "./queue-timeout-error";
import { RequestTimeoutError } from "./request-timeout-error";
import { SchemaValidationError } from "./schema-validation-error";
import { isObject } from "./is-object";

const ERROR_MAP: Record<string, new (...args: ConstructorParameters<typeof AFMBError>) => AFMBError> = {
  MODEL_UNAVAILABLE: ModelUnavailableError,
  SCHEMA_INVALID: SchemaValidationError,
  SCHEMA_UNSUPPORTED_KEYWORD: SchemaValidationError,
  GENERATION_FAILED: GenerationFailedError,
  TIMEOUT: RequestTimeoutError,
  QUEUE_FULL: QueueFullError,
  QUEUE_TIMEOUT: QueueTimeoutError,
  INVALID_REQUEST: ProtocolError,
  METHOD_NOT_FOUND: ProtocolError,
  INTERNAL_ERROR: ProtocolError
};

/** Map bridge error payloads into concrete AFMB error types. */
export function errorFromPayload(payload: Record<string, unknown>): AFMBError {
  const code = String(payload.code ?? "INTERNAL_ERROR");
  const message = String(payload.message ?? "Unknown bridge error");
  const retryable = Boolean(payload.retryable ?? false);
  const details = isObject(payload.details) ? payload.details : {};
  const ErrorType = ERROR_MAP[code] ?? AFMBError;
  return new ErrorType(code, message, retryable, details);
}
