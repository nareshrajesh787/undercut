import type { ReactNode } from "react";
import { colorOf, INK_ON_FILL, letterOf, nameOf } from "../lib/compound";

export function PageHead({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <header className="pb-2 pt-6">
      <h1>{title}</h1>
      {children && <div className="mt-4 max-w-[62ch] text-lg text-muted">{children}</div>}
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
