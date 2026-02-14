import type {
  EmbeddingModelV3,
  ImageModelV3,
  LanguageModelV3,
  NoSuchModelError as NoSuchModelErrorType,
  ProviderV3
} from "@ai-sdk/provider";
import { NoSuchModelError } from "@ai-sdk/provider";

import { AFMBClient, type AFMBClientOptions } from "../client";
import { AFMBLanguageModelV3 } from "./language-model-v3";
import type { AFMBAISDKProviderSettings, AFMBLanguageModelClient } from "./types";

export type AFMBAISDKProvider = ProviderV3 & {
  (modelId: string): LanguageModelV3;
  close(): Promise<void>;
};

/** Create a Vercel AI SDK ProviderV3 adapter backed by AFMB. */
export function createAFMBAISDKProvider(
  settings: AFMBAISDKProviderSettings = {}
): AFMBAISDKProvider {
  const providerName = settings.providerName ?? "afmb";
  const defaultMode = settings.defaultMode ?? "native";
  let client: AFMBLanguageModelClient | undefined;

  const getClient = (): AFMBLanguageModelClient => {
    if (!client) {
      const factory = settings.clientFactory ?? ((options: AFMBClientOptions) => new AFMBClient(options));
      client = factory(toClientOptions(settings));
    }
    return client;
  };

  const languageModel = (modelId: string): LanguageModelV3 =>
    new AFMBLanguageModelV3({
      providerName,
      modelId,
      defaultMode,
      getClient
    });

  const provider = Object.assign((modelId: string) => languageModel(modelId), {
    specificationVersion: "v3" as const,
    languageModel,
    embeddingModel: (modelId: string): EmbeddingModelV3 => {
      throw noSuchModelError(modelId, "embeddingModel");
    },
    imageModel: (modelId: string): ImageModelV3 => {
      throw noSuchModelError(modelId, "imageModel");
    },
    close: async (): Promise<void> => {
      if (client?.close) {
        await client.close();
      }
      client = undefined;
    }
  }) as AFMBAISDKProvider;

  return provider;
}

function toClientOptions(settings: AFMBAISDKProviderSettings): AFMBClientOptions {
  const { providerName: _providerName, defaultMode: _defaultMode, clientFactory: _factory, ...rest } = settings;
  return rest;
}

function noSuchModelError(
  modelId: string,
  modelType: "embeddingModel" | "imageModel"
): NoSuchModelErrorType {
  return new NoSuchModelError({
    modelId,
    modelType,
    message: `AFMB only supports language models. ${modelType} is unavailable.`
  });
}
