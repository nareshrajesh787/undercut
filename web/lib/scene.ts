// Pure helpers for the night-race scene and the scroll-driven story (SPEC §10.3).
// Tyres, pit laps and neutralization periods come from exported data. Positions along the
// lap are illustrative (the export holds no gaps), and every caption says so.
import type { Neutralization, Stint } from "./types";

export const clamp = (x: number, a = 0, b = 1): number => Math.min(b, Math.max(a, x));
export const lerp = (a: number, b: number, t: number): number => a + (b - a) * t;
export const mod1 = (x: number): number => ((x % 1) + 1) % 1;
export function smooth(a: number, b: number, x: number): number {
  const t = clamp((x - a) / (b - a));
  return t * t * (3 - 2 * t);
}

/** 0..1 progress of a block through the viewport: 0 when its top is at `anchor` of the viewport height, 1 when its bottom is. */
export function scrollProgress(top: number, height: number, vh: number, anchor = 0.55): number {
  return clamp((vh * anchor - top) / Math.max(height, 1));
}

/** Lap number (1-indexed) for a 0..1 progress over `n` laps. */
export function lapForProgress(p: number, n: number): number {
  return Math.min(n, Math.max(1, 1 + Math.floor(clamp(p) * n)));
}

export function stintAt(stints: Stint[], lap: number): Stint | null {
  return stints.find((s) => s.start_lap <= lap && lap <= s.end_lap) ?? null;
}
/** True when a stop ends the stint that covers `lap` (the car pits at the end of that lap). */
export function pitsOnLap(stints: Stint[], lap: number): boolean {
  return stints.some((s, k) => s.end_lap === lap && k < stints.length - 1);
}
export function neutralizedAt(neuts: Neutralization[], lap: number): string | null {
  return neuts.find((n) => n.start_lap <= lap && lap <= n.end_lap)?.type ?? null;
}

/** How far a car sits towards the pit lane (0 on track, 1 in the lane) at lap fraction `frac`. */
export function pitBlend(frac: number, pitsThisLap: boolean, pittedLastLap: boolean): number {
  let b = 0;
  if (pitsThisLap) b = Math.max(b, smooth(0.8, 0.95, frac));
  if (pittedLastLap) b = Math.max(b, 1 - smooth(0.02, 0.14, frac));
  return b;
}

export const PACE_REV_PER_S = 0.05;
export const SLOT_GAP = 0.0105;
/** Fraction of the lap (0..1) where car `order` sits on the loop. `spacing` squeezes the train behind a safety car. */
export function trainPhase(order: number, timeS: number, spacing: number): number {
  const wobble = 0.0035 * Math.sin(timeS * 0.7 + order * 1.7);
  return mod1(0.62 + timeS * PACE_REV_PER_S - order * SLOT_GAP * spacing + wobble);
}

/** Share of the field on each compound at `lap`, for the mix bar. Values sum to 1 (or the object is empty when no car runs). */
export function compoundMix(drivers: { stints: Stint[] }[], lap: number): Record<string, number> {
  const out: Record<string, number> = {};
  let n = 0;
  for (const d of drivers) {
    const s = stintAt(d.stints, lap);
    if (!s) continue;
    out[s.compound] = (out[s.compound] ?? 0) + 1;
    n += 1;
  }
  for (const k of Object.keys(out)) out[k] = out[k]! / n;
  return out;
}

export function pct(v: number, max: number): number {
  return max <= 0 ? 0 : clamp(v / max) * 100;
}
