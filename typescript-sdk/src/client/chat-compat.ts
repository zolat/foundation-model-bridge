import { AFMBError } from "../errors";
import type {
  ChatCompletion,
  ChatCompletionsCreateParams,
  CompatMode
} from "../types";

export function parseMessages(messages: ChatCompletionsCreateParams["messages"]): {
  system?: string;
  prompt: string;
} {
  if (!Array.isArray(messages) || messages.length === 0) {
    throw new AFMBError("INVALID_REQUEST", "messages must be a non-empty array");
  }

  const systemParts: string[] = [];
  const promptParts: string[] = [];
  for (const message of messages) {
    const role = message.role ?? "user";
    const text = contentToText(message.content);
    if (!text) {
      continue;
    }
    if (role === "system") {
      systemParts.push(text);
      continue;
    }
    promptParts.push(`${role}: ${text}`);
  }

  return {
    system: systemParts.length ? systemParts.join("\n") : undefined,
    prompt: promptParts.join("\n").trim()
  };
}

export function contentToText(
  content: ChatCompletionsCreateParams["messages"][number]["content"]
): string {
  if (typeof content === "string") {
    return content;
  }
  if (!Array.isArray(content)) {
    return "";
  }

  const parts: string[] = [];
  for (const item of content) {
    if (item?.type === "text" && typeof item.text === "string") {
      parts.push(item.text);
    }
  }
  return parts.join("\n");
}

export function buildCompatTags(
  mode: CompatMode,
  incoming?: Record<string, unknown>
): Record<string, unknown> {
  return {
    compat_api: "chat_completions",
    compat_mode: mode,
    ...(incoming ?? {})
  };
}

export function toChatCompletion(input: {
  text: string;
  model: string;
  promptTokens: number;
  completionTokens: number;
}): ChatCompletion {
  const created = Math.floor(Date.now() / 1000);
  return {
    id: `chatcmpl_${randomId()}`,
    object: "chat.completion",
    created,
    model: input.model,
    choices: [
      {
        index: 0,
        message: { role: "assistant", content: input.text },
        finish_reason: "stop"
      }
    ],
    usage: {
      prompt_tokens: input.promptTokens,
      completion_tokens: input.completionTokens,
      total_tokens: input.promptTokens + input.completionTokens
    }
  };
}

function randomId(): string {
  return Math.random().toString(36).slice(2, 12) + Math.random().toString(36).slice(2, 12);
}
