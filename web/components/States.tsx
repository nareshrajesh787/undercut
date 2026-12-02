import type { ReactNode } from "react";
import { LIVERIES, SideCar } from "./Cars";

export function Loading({ what }: { what: string }) {
  return (
    <div role="status" className="card flex items-center gap-3 text-muted">
      <span aria-hidden="true" className="inline-block h-4 w-4 animate-spin rounded-full border-2 border-accent border-t-transparent" />
      <span>Loading {what}...</span>
    </div>
  );
}
export function ErrorBox({ message }: { message: string }) {
  return (
    <p role="alert" className="rounded-xl border border-hot bg-panel p-4 text-danger">
      Could not load data. {message}
    </p>
  );
}
export function Empty({ children }: { children: ReactNode }) {
  return (
    <div className="flex items-center gap-4 rounded-xl border border-dashed border-line bg-panel/70 p-4 text-muted">
      <SideCar livery={LIVERIES[3]} tyre="#2a3668" className="hidden w-28 shrink-0 opacity-70 sm:block" />
      <div>{children}</div>
    </div>
  );
}
