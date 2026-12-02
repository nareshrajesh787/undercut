import type { ReactNode } from "react";
import { colorOf, INK_ON_FILL, letterOf, nameOf } from "../lib/compound";

export function PageHead({ eyebrow, title, children }: { eyebrow: string; title: string; children?: ReactNode }) {
  return (
    <header className="reveal relative mb-6 overflow-hidden rounded-2xl border border-line stripe-bg bg-panel/60 p-5 sm:p-8">
      <div className="kerb-top absolute inset-x-0 top-0" aria-hidden="true" />
      <p className="eyebrow !mt-1">{eyebrow}</p>
      <h1 className="mt-1">{title}</h1>
      {children && <div className="mt-3 max-w-3xl text-muted">{children}</div>}
    </header>
  );
}

export function CompoundChip({ compound, label }: { compound: string; label?: string }) {
  return (
    <span className="chip">
      <span className="chip-dot" style={{ background: colorOf(compound), color: INK_ON_FILL }} aria-hidden="true">
        {letterOf(compound)}
      </span>
      {label ?? nameOf(compound)}
    </span>
  );
}

export function Legend() {
  return (
    <ul className="!mt-2 flex flex-wrap gap-2" aria-label="Tyre compound key">
      {["SOFT", "MEDIUM", "HARD"].map((c) => (
        <li key={c}>
          <CompoundChip compound={c} />
        </li>
      ))}
    </ul>
  );
}
