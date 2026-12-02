"use client";
import { createContext, useContext, useRef, type ReactNode } from "react";

export type Mode = "hero" | "undercut" | "wear" | "sc" | "learn" | "evidence";

/** Two cars the undercut beat puts in the spotlight. Positions are fractions of a lap. */
export interface Highlight {
  lead: number;
  chase: number;
  leadColor: string;
  chaseColor: string;
  chaseInPit: boolean;
  gapLabel: string;
}

export interface SceneState {
  mode: Mode;
  /** Race lap (float). The fractional part places cars in the pit-entry window. */
  lap: number;
  /** 0 = green, 1 = safety car out (amber lights, field bunches up). */
  sc: number;
  /** Bumped to fire a pulse ring on the start line. */
  pulse: number;
  hl: Highlight | null;
}

/** One mutable scene shared by the story and the canvas. The canvas reads it every frame. */
export class SceneStore {
  state: SceneState = { mode: "hero", lap: 1.5, sc: 0, pulse: 0, hl: null };
  private subs = new Set<() => void>();
  set(patch: Partial<SceneState>): void {
    Object.assign(this.state, patch);
    this.subs.forEach((f) => f());
  }
  subscribe(f: () => void): () => void {
    this.subs.add(f);
    return () => this.subs.delete(f);
  }
}

const Ctx = createContext<SceneStore | null>(null);

export function SceneProvider({ children }: { children: ReactNode }) {
  const ref = useRef<SceneStore | null>(null);
  ref.current ??= new SceneStore();
  return <Ctx.Provider value={ref.current}>{children}</Ctx.Provider>;
}

export function useScene(): SceneStore {
  const s = useContext(Ctx);
  if (!s) throw new Error("useScene needs a SceneProvider");
  return s;
}
