import type { AFMBObjectSchema } from "../types";

export const BASIC_COMPLETION_SCHEMA = {
  type: "object",
  properties: {
    output: {
      type: "string",
      description: "Generated output goes here."
    }
  },
  required: ["output"]
} as const satisfies AFMBObjectSchema;
