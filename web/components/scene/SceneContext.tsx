"use client";
import { createContext, useContext, useRef, type ReactNode } from "react";

/** Two cars the undercut demo puts in the spotlight. Positions are fractions of a lap. */
export interface Highlight {
  lead: number;
  chase: number;
  leadColor: string;
  chaseColor: string;
  chaseInPit: boolean;
  gapLabel: string;
}

export interface SceneState {
  /** "field" shows every driver; "duel" dims the field and spotlights two cars. */
  mode: "field" | "duel";
  /** Race lap (float). The fractional part places cars in the pit-entry window. */
  lap: number;
  hl: Highlight | null;
}

/** One mutable scene shared by a page section and its canvas. The canvas reads it every frame. */
export class SceneStore {
  state: SceneState;
  private subs = new Set<() => void>();
  constructor(mode: SceneState["mode"], lap: number) {
    this.state = { mode, lap, hl: null };
  }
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

export function SceneProvider({ mode, lap, children }: { mode: SceneState["mode"]; lap: number; children: ReactNode }) {
  const ref = useRef<SceneStore | null>(null);
  ref.current ??= new SceneStore(mode, lap);
  return <Ctx.Provider value={ref.current}>{children}</Ctx.Provider>;
}

export function useScene(): SceneStore {
  const s = useContext(Ctx);
  if (!s) throw new Error("useScene needs a SceneProvider");
  return s;
}
