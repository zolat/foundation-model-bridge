import type { TypeOf as ZodTypeOf, ZodTypeAny } from "zod";

export type StreamEventType =
  | "token"
  | "partial_structured"
  | "usage"
  | "done"
  | "error";

export type JSONSchema = Record<string, unknown>;

export type AFMBScalarTypeName = "string" | "number" | "integer" | "boolean";
export type AFMBSchemaTypeName = "object" | "array" | AFMBScalarTypeName;

type AFMBSchemaMetadata = {
  description?: string;
};

export type AFMBStringSchema = AFMBSchemaMetadata & {
  type: "string";
  enum?: readonly string[];
  const?: string;
  minLength?: number;
  maxLength?: number;
};

export type AFMBNumberSchema = AFMBSchemaMetadata & {
  type: "number";
  enum?: readonly number[];
  const?: number;
  minimum?: number;
  maximum?: number;
};

export type AFMBIntegerSchema = AFMBSchemaMetadata & {
  type: "integer";
  enum?: readonly number[];
  const?: number;
  minimum?: number;
  maximum?: number;
};

export type AFMBBoolSchema = AFMBSchemaMetadata & {
  type: "boolean";
  enum?: readonly boolean[];
  const?: boolean;
};

export type AFMBArraySchema = AFMBSchemaMetadata & {
  type: "array";
  items: AFMBSubsetSchema;
};

export type AFMBObjectSchema = AFMBSchemaMetadata & {
  type?: "object";
  properties?: Record<string, AFMBSubsetSchema>;
  required?: readonly string[];
  $defs?: Record<string, AFMBSubsetSchema>;
  definitions?: Record<string, AFMBSubsetSchema>;
};

export type AFMBRefSchema = AFMBSchemaMetadata & {
  $ref: `#/${string}`;
};

export type AFMBNullableTypeUnionSchema = AFMBSchemaMetadata & {
  type: readonly [AFMBSchemaTypeName | "null", ...(AFMBSchemaTypeName | "null")[]];
};

export type AFMBAnyOfSchema = AFMBSchemaMetadata & {
  anyOf: readonly AFMBSubsetSchema[];
};

export type AFMBOneOfSchema = AFMBSchemaMetadata & {
  oneOf: readonly AFMBSubsetSchema[];
};

export type AFMBSubsetSchema =
  | AFMBStringSchema
  | AFMBNumberSchema
  | AFMBIntegerSchema
  | AFMBBoolSchema
  | AFMBArraySchema
  | AFMBObjectSchema
  | AFMBRefSchema
  | AFMBNullableTypeUnionSchema
  | AFMBAnyOfSchema
  | AFMBOneOfSchema;

type AFMBProperties<TSchema> = TSchema extends { properties: infer TProperties }
  ? TProperties extends Record<string, AFMBSubsetSchema>
    ? TProperties
    : never
  : never;

type AFMBRequiredKeys<TSchema> = TSchema extends {
  required: readonly (infer TKey)[] | undefined;
}
  ? Extract<TKey, string>
  : never;

type AFMBInferTypeName<TType extends AFMBSchemaTypeName> = TType extends "string"
  ? string
  : TType extends "number"
    ? number
    : TType extends "integer"
      ? number
      : TType extends "boolean"
        ? boolean
        : TType extends "array"
          ? unknown[]
          : Record<string, unknown>;

type AFMBObjectShape<
  TProperties extends Record<string, AFMBSubsetSchema>,
  TRequired extends readonly string[] | undefined
> = {
  properties: TProperties;
  required: TRequired;
};

type AFMBInferObject<TSchema extends { properties: Record<string, AFMBSubsetSchema> }> = {
  [TKey in keyof AFMBProperties<TSchema> as TKey extends AFMBRequiredKeys<TSchema>
    ? TKey
    : never]-?: AFMBInferSchema<AFMBProperties<TSchema>[TKey]>;
} & {
  [TKey in keyof AFMBProperties<TSchema> as TKey extends AFMBRequiredKeys<TSchema>
    ? never
    : TKey]?: AFMBInferSchema<AFMBProperties<TSchema>[TKey]>;
};

export type AFMBInferSchema<TSchema> = TSchema extends {
  type: "array";
  items: infer TItems extends AFMBSubsetSchema;
}
  ? AFMBInferSchema<TItems>[]
  : TSchema extends {
      type: "object";
      properties: infer TProps extends Record<string, AFMBSubsetSchema>;
      required?: infer TRequired extends readonly string[] | undefined;
    }
    ? AFMBInferObject<AFMBObjectShape<TProps, TRequired>>
    : TSchema extends {
        properties: infer TProps extends Record<string, AFMBSubsetSchema>;
        required?: infer TRequired extends readonly string[] | undefined;
      }
      ? AFMBInferObject<AFMBObjectShape<TProps, TRequired>>
      : TSchema extends { type: infer TType }
        ? TType extends readonly (AFMBSchemaTypeName | "null")[]
          ? AFMBInferTypeName<Extract<Exclude<TType[number], "null">, AFMBSchemaTypeName>>
          : TType extends AFMBSchemaTypeName
            ? AFMBInferTypeName<TType>
            : unknown
        : TSchema extends AFMBAnyOfSchema | AFMBOneOfSchema | AFMBRefSchema
          ? unknown
          : unknown;

export type InferStructuredOutput<TSchema> = TSchema extends ZodTypeAny
  ? ZodTypeOf<TSchema>
  : TSchema extends AFMBSubsetSchema
    ? AFMBInferSchema<TSchema>
    : unknown;

export type Usage = {
  prompt_tokens: number;
  completion_tokens: number;
};

export type GenerateResult = {
  text: string;
  model: string;
  usage: Usage;
  tags?: Record<string, unknown>;
};

export type StructuredGenerateResult<T> = {
  object: T;
  model: string;
  usage: Usage;
  tags?: Record<string, unknown>;
};

export type StreamEvent = {
  type: StreamEventType;
  payload: Record<string, unknown> | null;
};

export type GenerateOptions = {
  prompt: string;
  system?: string;
  model?: string;
  temperature?: number;
  max_tokens?: number;
  tags?: Record<string, unknown>;
};

export type StructuredGenerateOptions<TSchema> = GenerateOptions & {
  schema: TSchema;
};

export type ChatRole = "system" | "user" | "assistant" | "tool";

export type ChatMessageContentPart = {
  type: "text";
  text: string;
};

export type ChatMessage = {
  role: ChatRole;
  content: string | ChatMessageContentPart[];
};

export type CompatMode = "basic" | "native";

export type ChatCompletionsCreateParams = {
  model?: string;
  messages: ChatMessage[];
  temperature?: number;
  max_tokens?: number;
  stream?: boolean;
  afmb_mode?: CompatMode;
  tags?: Record<string, unknown>;
};

export type ChatCompletionChoice = {
  index: number;
  message: {
    role: "assistant";
    content: string;
  };
  finish_reason: "stop";
};

export type ChatCompletion = {
  id: string;
  object: "chat.completion";
  created: number;
  model: string;
  choices: ChatCompletionChoice[];
  usage: {
    prompt_tokens: number;
    completion_tokens: number;
    total_tokens: number;
  };
};

export type ChatCompletionChunk = {
  id: string;
  object: "chat.completion.chunk";
  created: number;
  model: string;
  choices: Array<{
    index: number;
    delta: {
      role?: "assistant";
      content?: string;
    };
    finish_reason: "stop" | null;
  }>;
};
