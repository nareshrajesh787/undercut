"use client";
import type { SandboxRequest, SandboxResult } from "./sandbox";
import type { WorkerIn, WorkerOut } from "./engine.worker";

/** Thin promise wrapper around the engine web worker. */
export class EngineClient {
  private worker: Worker;
  private next = 1;
  private pending = new Map<number, { resolve: (r: SandboxResult) => void; reject: (e: Error) => void }>();

  constructor() {
    this.worker = new Worker(new URL("./engine.worker.ts", import.meta.url), { type: "module" });
    this.worker.onmessage = (e: MessageEvent<WorkerOut>) => {
      const p = this.pending.get(e.data.id);
      if (!p) return;
      this.pending.delete(e.data.id);
      if (e.data.ok) p.resolve(e.data.result);
      else p.reject(new Error(e.data.error));
    };
    this.worker.onerror = (e) => {
      for (const p of this.pending.values()) p.reject(new Error(e.message));
      this.pending.clear();
    };
  }

  run(req: SandboxRequest): Promise<SandboxResult> {
    const id = this.next++;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.worker.postMessage({ id, req } satisfies WorkerIn);
    });
  }

  terminate(): void {
    this.worker.terminate();
    this.pending.clear();
  }
}
