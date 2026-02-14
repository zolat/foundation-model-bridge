import type { LanguageModelV3Usage } from "@ai-sdk/provider";

import type { Usage } from "../types";

export function toLanguageModelUsage(usage: Usage): LanguageModelV3Usage {
  return {
    inputTokens: {
      total: usage.prompt_tokens,
      noCache: undefined,
      cacheRead: undefined,
      cacheWrite: undefined
    },
    outputTokens: {
      total: usage.completion_tokens,
      text: usage.completion_tokens,
      reasoning: undefined
    }
  };
}

export function emptyLanguageModelUsage(): LanguageModelV3Usage {
  return {
    inputTokens: {
      total: undefined,
      noCache: undefined,
      cacheRead: undefined,
      cacheWrite: undefined
    },
    outputTokens: {
      total: undefined,
      text: undefined,
      reasoning: undefined
    }
  };
}
