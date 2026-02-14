import { AFMBError } from "../errors";

type QueueWaiter = {
  resolve: (release: () => void) => void;
  reject: (error: AFMBError) => void;
  timer?: NodeJS.Timeout;
};

type QueueControllerOptions = {
  enabled: boolean;
  maxConcurrentRequests: number;
  maxQueueSize: number;
  queueTimeoutMs?: number;
};

export class QueueController {
  private readonly enabled: boolean;
  private readonly maxConcurrentRequests: number;
  private readonly maxQueueSize: number;
  private readonly queueTimeoutMs?: number;

  private queueRunning = 0;
  private queueWaiting = 0;
  private queueWaiters: QueueWaiter[] = [];

  constructor(options: QueueControllerOptions) {
    this.enabled = options.enabled;
    this.maxConcurrentRequests = Math.max(1, options.maxConcurrentRequests);
    this.maxQueueSize = Math.max(1, options.maxQueueSize);
    this.queueTimeoutMs = options.queueTimeoutMs;
  }

  async acquire(): Promise<() => void> {
    if (!this.enabled) {
      return () => {};
    }

    const totalQueued = this.queueRunning + this.queueWaiting;
    if (totalQueued >= this.maxQueueSize) {
      throw new AFMBError(
        "QUEUE_FULL",
        `Request queue is full (${totalQueued}/${this.maxQueueSize})`,
        true
      );
    }

    if (this.queueRunning < this.maxConcurrentRequests && this.queueWaiting === 0) {
      this.queueRunning += 1;
      return this.makeRelease();
    }

    this.queueWaiting += 1;

    return new Promise<() => void>((resolve, reject) => {
      const waiter: QueueWaiter = {
        resolve,
        reject
      };

      if (typeof this.queueTimeoutMs === "number" && this.queueTimeoutMs > 0) {
        waiter.timer = setTimeout(() => {
          const index = this.queueWaiters.indexOf(waiter);
          if (index >= 0) {
            this.queueWaiters.splice(index, 1);
            this.queueWaiting = Math.max(0, this.queueWaiting - 1);
          }
          waiter.reject(
            new AFMBError(
              "QUEUE_TIMEOUT",
              `Timed out waiting for request slot after ${this.queueTimeoutMs}ms`,
              true
            )
          );
        }, this.queueTimeoutMs);
      }

      this.queueWaiters.push(waiter);
      this.drain();
    });
  }

  rejectWaiters(code: string, message: string): void {
    while (this.queueWaiters.length > 0) {
      const waiter = this.queueWaiters.shift();
      if (!waiter) {
        break;
      }
      if (waiter.timer) {
        clearTimeout(waiter.timer);
      }
      waiter.reject(new AFMBError(code, message, true));
    }
    this.queueWaiting = 0;
    this.queueRunning = 0;
  }

  private makeRelease(): () => void {
    let released = false;
    return () => {
      if (released) {
        return;
      }
      released = true;
      this.queueRunning = Math.max(0, this.queueRunning - 1);
      this.drain();
    };
  }

  private drain(): void {
    if (!this.enabled) {
      return;
    }

    while (this.queueRunning < this.maxConcurrentRequests && this.queueWaiters.length > 0) {
      const waiter = this.queueWaiters.shift();
      if (!waiter) {
        break;
      }
      if (waiter.timer) {
        clearTimeout(waiter.timer);
      }
      this.queueWaiting = Math.max(0, this.queueWaiting - 1);
      this.queueRunning += 1;
      waiter.resolve(this.makeRelease());
    }
  }
}
