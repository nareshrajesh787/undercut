import type { ReactNode } from "react";

export function Loading({ what }: { what: string }) {
  return (
    <p role="status" className="rounded border border-line bg-panel p-4 text-muted">
      Loading {what}...
    </p>
  );
}
export function ErrorBox({ message }: { message: string }) {
  return (
    <p role="alert" className="rounded border border-danger bg-panel p-4 text-danger">
      Could not load data. {message}
    </p>
  );
}
export function Empty({ children }: { children: ReactNode }) {
  return <div className="rounded border border-dashed border-line bg-panel p-4 text-muted">{children}</div>;
}
