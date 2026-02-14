import type { JSONSchema } from "../types";

export const BASIC_COMPLETION_SCHEMA: JSONSchema = {
  type: "object",
  properties: {
    output: {
      type: "string",
      description: "Generated output goes here."
    }
  },
  required: ["output"]
};
