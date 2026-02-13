import { describe, expect, it } from "vitest";

import { ModelUnavailableError, errorFromPayload } from "../src/errors";

describe("error mapping", () => {
  it("maps payload code to typed error", () => {
    const err = errorFromPayload({
      code: "MODEL_UNAVAILABLE",
      message: "Model missing",
      retryable: false,
      details: {}
    });

    expect(err).toBeInstanceOf(ModelUnavailableError);
    expect(err.code).toBe("MODEL_UNAVAILABLE");
  });
});
