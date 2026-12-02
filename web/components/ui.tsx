import type { ReactNode } from "react";
import { colorOf, INK_ON_FILL, letterOf, nameOf } from "../lib/compound";

/** Wraps a page and sets its accent colour (section rules, big numbers, focus and hover). */
export function Accent({ accent, children }: { accent: string; children: ReactNode }) {
  return (
    <div style={{ "--accent": accent } as React.CSSProperties}>{children}</div>
  );
}

export function PageHead({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <header className="pb-8 pt-6">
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
