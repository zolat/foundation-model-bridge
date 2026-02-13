export type StreamEventType =
  | "token"
  | "partial_structured"
  | "usage"
  | "done"
  | "error";

export type JSONSchema = Record<string, unknown>;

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
