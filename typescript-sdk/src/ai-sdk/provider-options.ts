import type { SharedV3ProviderOptions } from "@ai-sdk/provider";

import type { AFMBProviderCallOptions } from "./types";

export function resolveAFMBProviderOptions(
  providerOptions: SharedV3ProviderOptions | undefined
): AFMBProviderCallOptions {
  const raw = providerOptions?.afmb;
  if (!isObject(raw)) {
    return {};
  }

  return {
    mode: parseMode(raw.mode),
    system: typeof raw.system === "string" ? raw.system : undefined,
    tags: isObject(raw.tags) ? raw.tags : undefined
  };
}

function parseMode(value: unknown): "basic" | "native" | undefined {
  return value === "basic" || value === "native" ? value : undefined;
}

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
