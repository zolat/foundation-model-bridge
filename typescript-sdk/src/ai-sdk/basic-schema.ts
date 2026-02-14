export const BASIC_COMPLETION_SCHEMA: Record<string, unknown> = {
  type: "object",
  properties: {
    output: {
      type: "string",
      description: "Assistant output text."
    }
  },
  required: ["output"]
};

export const RELAXED_OBJECT_SCHEMA: Record<string, unknown> = {
  type: "object",
  additionalProperties: true
};
