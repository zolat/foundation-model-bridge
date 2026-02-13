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
