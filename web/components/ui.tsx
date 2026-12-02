import type { ReactNode } from "react";
import { colorOf, INK_ON_FILL, letterOf, nameOf } from "../lib/compound";

/** Wraps a page and sets its accent: `accent` on dark surfaces, `paper` (a darker shade) on paper. */
export function Accent({ accent, paper, children }: { accent: string; paper?: string; children: ReactNode }) {
  return (
    <div style={{ "--accent": accent, "--accent-paper": paper ?? "#10141b" } as React.CSSProperties}>{children}</div>
  );
}

export function PageHead({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <header className="wrap pb-8 pt-8">
      <h1>{title}</h1>
      {children && <div className="mt-4 max-w-[62ch] text-lg text-muted">{children}</div>}
    </header>
  );
}

/** A pale analysis surface. A lap-line edge steps down from the dark page above it. */
export function Paper({ children, end = true }: { children: ReactNode; end?: boolean }) {
  return (
    <div className="mt-6">
      <div className="edge edge-top" aria-hidden="true" />
      <div className="paper">
        <div className="wrap py-10">{children}</div>
      </div>
      {end && <div className="edge edge-bottom" aria-hidden="true" />}
    </div>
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
