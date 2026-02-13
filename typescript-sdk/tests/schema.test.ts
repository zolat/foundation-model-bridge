import { describe, expect, it } from "vitest";
import { z } from "zod";

import { parseStructuredOutput, schemaToJSONSchema } from "../src/schema";

describe("schema conversion", () => {
  it("converts zod schema to json schema", () => {
    const schema = z.object({
      vendor: z.string(),
      total: z.number()
    });

    const jsonSchema = schemaToJSONSchema(schema);
    expect(jsonSchema).toHaveProperty("type", "object");
    expect(jsonSchema).toHaveProperty("properties");
  });

  it("parses output through zod", () => {
    const schema = z.object({
      vendor: z.string(),
      total: z.number()
    });

    const parsed = parseStructuredOutput<{ vendor: string; total: number }>(
      { vendor: "Coffee", total: 8.5 },
      schema
    );

    expect(parsed.vendor).toBe("Coffee");
    expect(parsed.total).toBe(8.5);
  });
});
