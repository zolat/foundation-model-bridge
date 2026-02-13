import { describe, expect, it } from "vitest";

import { KnownTag, withTag } from "../src/tags";

describe("tags helpers", () => {
  it("merges tags", () => {
    const tags = withTag({ tenant: "acme" }, KnownTag.USE_CASE, "invoice");
    expect(tags.tenant).toBe("acme");
    expect(tags.use_case).toBe("invoice");
  });
});
