// Web worker entry (SPEC §10.4): runs the DP and simulator off the main thread.
import { runSandbox } from "./sandbox";
import type { SandboxRequest, SandboxResult } from "./sandbox";

export interface WorkerIn {
  id: number;
  req: SandboxRequest;
}
export type WorkerOut =
  | { id: number; ok: true; result: SandboxResult }
  | { id: number; ok: false; error: string };

const ctx = self as unknown as Worker;

ctx.onmessage = (e: MessageEvent<WorkerIn>) => {
  const { id, req } = e.data;
  try {
    const result = runSandbox(req);
    ctx.postMessage({ id, ok: true, result } satisfies WorkerOut);
  } catch (err) {
    ctx.postMessage({ id, ok: false, error: String(err) } satisfies WorkerOut);
  }
};
