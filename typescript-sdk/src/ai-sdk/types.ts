import type { AFMBClientOptions } from "../client";
import type {
  CompatMode,
  GenerateOptions,
  GenerateResult,
  StreamEvent,
  StructuredGenerateOptions,
  StructuredGenerateResult
} from "../types";

export type AFMBLanguageModelClient = {
  generate(options: GenerateOptions): Promise<GenerateResult>;
  generateStructured<T = unknown>(
    options: StructuredGenerateOptions<Record<string, unknown>>
  ): Promise<StructuredGenerateResult<T>>;
  streamGenerate(options: GenerateOptions): AsyncGenerator<StreamEvent, void, unknown>;
  streamGenerateStructured(
    options: StructuredGenerateOptions<Record<string, unknown>>
  ): AsyncGenerator<StreamEvent, void, unknown>;
  close?(): Promise<void>;
};

export type AFMBClientFactory = (options: AFMBClientOptions) => AFMBLanguageModelClient;

export type AFMBProviderCallOptions = {
  mode?: CompatMode;
  system?: string;
  tags?: Record<string, unknown>;
};

export type AFMBAISDKProviderSettings = AFMBClientOptions & {
  providerName?: string;
  defaultMode?: CompatMode;
  clientFactory?: AFMBClientFactory;
};
