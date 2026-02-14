import { z, type ZodTypeAny } from "zod";
import { zodToJsonSchema } from "zod-to-json-schema";

import type { JSONSchema } from "./types";

/** Convert a Zod schema or JSON Schema input into JSON Schema. */
export function schemaToJSONSchema(schema: ZodTypeAny | JSONSchema): JSONSchema {
  if (isZodSchema(schema)) {
    return zodToJsonSchema(schema, { target: "jsonSchema7" }) as JSONSchema;
  }
  return schema;
}

/** Validate structured output with Zod when a Zod schema is provided. */
export function parseStructuredOutput<T>(
  payload: unknown,
  schema: ZodTypeAny | JSONSchema
): T {
  if (isZodSchema(schema)) {
    return schema.parse(payload) as T;
  }
  return payload as T;
}

function isZodSchema(schema: ZodTypeAny | JSONSchema): schema is ZodTypeAny {
  return schema instanceof z.ZodType;
}
