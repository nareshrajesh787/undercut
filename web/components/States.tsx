import type { ReactNode } from "react";
import { LIVERIES, SideCar } from "./Cars";

export function Loading({ what }: { what: string }) {
  return (
    <div role="status" className="flex items-center gap-3 border-t border-line py-4 text-muted">
      <span aria-hidden="true" className="inline-block h-4 w-4 animate-spin rounded-full border-2 border-ink border-t-transparent" />
      <span>Loading {what}...</span>
    </div>
  );
}
export function ErrorBox({ message }: { message: string }) {
  return (
    <div role="alert" className="border-l-2 border-danger py-1 pl-4 text-danger">
      <p className="!mt-0 font-semibold">Could not load data.</p>
      <p className="!mt-1 text-ink">Check your connection and reload the page. If it keeps failing, the data files may be missing from this build. ({message})</p>
    </div>
  );
}
export function Empty({ children }: { children: ReactNode }) {
  return <div className="border-l-2 border-line py-1 pl-4 text-muted">{children}</div>;
}
