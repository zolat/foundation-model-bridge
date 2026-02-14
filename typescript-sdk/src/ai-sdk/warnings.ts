import type { LanguageModelV3CallOptions, SharedV3Warning } from "@ai-sdk/provider";

export function unsupportedOptionWarnings(options: LanguageModelV3CallOptions): SharedV3Warning[] {
  const warnings: SharedV3Warning[] = [];

  pushUnsupportedWarning(warnings, "stopSequences", options.stopSequences?.length ? "ignored" : undefined);
  pushUnsupportedWarning(warnings, "topP", options.topP != null ? "ignored" : undefined);
  pushUnsupportedWarning(warnings, "topK", options.topK != null ? "ignored" : undefined);
  pushUnsupportedWarning(
    warnings,
    "presencePenalty",
    options.presencePenalty != null ? "ignored" : undefined
  );
  pushUnsupportedWarning(
    warnings,
    "frequencyPenalty",
    options.frequencyPenalty != null ? "ignored" : undefined
  );
  pushUnsupportedWarning(warnings, "seed", options.seed != null ? "ignored" : undefined);
  pushUnsupportedWarning(
    warnings,
    "includeRawChunks",
    options.includeRawChunks ? "raw chunks are not emitted" : undefined
  );

  return warnings;
}

function pushUnsupportedWarning(
  warnings: SharedV3Warning[],
  feature: string,
  details: string | undefined
): void {
  if (!details) {
    return;
  }
  warnings.push({
    type: "unsupported",
    feature,
    details
  });
}
