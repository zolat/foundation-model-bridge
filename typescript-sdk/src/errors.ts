export class AFMBError extends Error {
  code: string;
  retryable: boolean;
  details: Record<string, unknown>;

  constructor(
    code: string,
    message: string,
    retryable = false,
    details: Record<string, unknown> = {}
  ) {
    super(`[${code}] ${message}`);
    this.name = "AFMBError";
    this.code = code;
    this.retryable = retryable;
    this.details = details;
  }
}

export class BridgeStartupError extends AFMBError {}
export class ProtocolError extends AFMBError {}
export class ModelUnavailableError extends AFMBError {}
export class SchemaValidationError extends AFMBError {}
export class GenerationFailedError extends AFMBError {}
export class RequestTimeoutError extends AFMBError {}
export class QueueFullError extends AFMBError {}
export class QueueTimeoutError extends AFMBError {}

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

export function errorFromPayload(payload: Record<string, unknown>): AFMBError {
  const code = String(payload.code ?? "INTERNAL_ERROR");
  const message = String(payload.message ?? "Unknown bridge error");
  const retryable = Boolean(payload.retryable ?? false);
  const details = isObject(payload.details) ? payload.details : {};
  const ErrorType = ERROR_MAP[code] ?? AFMBError;
  return new ErrorType(code, message, retryable, details);
}

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
