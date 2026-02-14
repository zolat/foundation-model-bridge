/** Base typed error returned by the AFMB SDK. */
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
