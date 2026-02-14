import type { StreamQueue } from "./stream-queue";

export type PendingRequest = {
  resolve: (value: Record<string, unknown>) => void;
  reject: (reason: unknown) => void;
  streamQueue?: StreamQueue;
};
