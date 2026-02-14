import type { GenerateResult, Usage } from "../types";

export function parseGenerateResult(value: Record<string, unknown>): GenerateResult {
  return {
    text: String(value.text ?? ""),
    model: String(value.model ?? ""),
    usage: parseUsage(value.usage),
    tags: isObject(value.tags) ? value.tags : undefined
  };
}

export function parseUsage(value: unknown): Usage {
  if (!isObject(value)) {
    return { prompt_tokens: 0, completion_tokens: 0 };
  }
  return {
    prompt_tokens: Number(value.prompt_tokens ?? 0),
    completion_tokens: Number(value.completion_tokens ?? 0)
  };
}

export function compact(value: Record<string, unknown>): Record<string, unknown> {
  return Object.fromEntries(Object.entries(value).filter(([, v]) => v !== undefined));
}

export function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
