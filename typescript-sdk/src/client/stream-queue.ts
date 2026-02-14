import type { StreamEvent } from "../types";

export type StreamQueue = {
  items: StreamEvent[];
  resolvers: Array<(event: StreamEvent) => void>;
};

export function createStreamQueue(): StreamQueue {
  return { items: [], resolvers: [] };
}

export function pushStreamQueue(queue: StreamQueue, event: StreamEvent): void {
  const resolver = queue.resolvers.shift();
  if (resolver) {
    resolver(event);
    return;
  }
  queue.items.push(event);
}

export function readStreamQueue(queue: StreamQueue): Promise<StreamEvent> {
  const item = queue.items.shift();
  if (item) {
    return Promise.resolve(item);
  }
  return new Promise<StreamEvent>((resolve) => {
    queue.resolvers.push(resolve);
  });
}
