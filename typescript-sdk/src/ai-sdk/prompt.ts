import {
  InvalidPromptError,
  UnsupportedFunctionalityError,
  type LanguageModelV3Prompt
} from "@ai-sdk/provider";

export type FlattenedPrompt = {
  prompt: string;
  system?: string;
};

export function flattenPrompt(options: {
  prompt: LanguageModelV3Prompt;
  additionalSystem?: string;
}): FlattenedPrompt {
  const systemParts: string[] = [];
  const promptParts: string[] = [];

  if (options.additionalSystem?.trim()) {
    systemParts.push(options.additionalSystem.trim());
  }

  for (const message of options.prompt) {
    if (message.role === "system") {
      if (message.content.trim()) {
        systemParts.push(message.content.trim());
      }
      continue;
    }

    if (message.role === "tool") {
      throw new UnsupportedFunctionalityError({
        functionality: "tool-messages",
        message: "AFMB AI SDK provider does not support tool messages."
      });
    }

    const roleLabel = message.role === "assistant" ? "assistant" : "user";
    const text = partsToText(
      roleLabel,
      message.content as unknown as Array<{ type: string; text?: string }>
    );
    if (text) {
      promptParts.push(text);
    }
  }

  const promptText = promptParts.join("\n").trim();
  if (!promptText) {
    throw new InvalidPromptError({
      prompt: options.prompt,
      message: "Prompt must include at least one text part."
    });
  }

  return {
    prompt: promptText,
    system: systemParts.length ? systemParts.join("\n") : undefined
  };
}

function partsToText(
  role: "user" | "assistant",
  parts: Array<{ type: string; text?: string }>
): string {
  const lines: string[] = [];

  for (const part of parts) {
    const type = part.type;

    if (type === "text" && typeof part.text === "string" && part.text.trim()) {
      lines.push(`${role}: ${part.text}`);
      continue;
    }

    if (role === "assistant" && type === "reasoning" && typeof part.text === "string" && part.text.trim()) {
      lines.push(`assistant: ${part.text}`);
      continue;
    }

    if (type === "file") {
      throw new UnsupportedFunctionalityError({
        functionality: "file-input",
        message: "AFMB AI SDK provider does not support file parts in prompts."
      });
    }

    if (type === "tool-call" || type === "tool-result" || type === "tool-approval-response") {
      throw new UnsupportedFunctionalityError({
        functionality: "tool-calling",
        message: "AFMB AI SDK provider does not support tool calling."
      });
    }
  }

  return lines.join("\n");
}
