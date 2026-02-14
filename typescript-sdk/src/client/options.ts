import type { CompatMode } from "../types";

export type AFMBClientOptions = {
  workerCmd?: string[];
  timeoutMs?: number;
  debug?: boolean;
  defaultModel?: string;
  defaultCompatMode?: CompatMode;
  queueEnabled?: boolean;
  maxConcurrentRequests?: number;
  maxQueueSize?: number;
  queueTimeoutMs?: number;
};
