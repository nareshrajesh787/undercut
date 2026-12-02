"use client";
import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
import NightTrack from "../scene/NightTrack";
import { useScene } from "../scene/SceneContext";
import { useReducedMotion } from "../../lib/motion";
import type { RaceData } from "../../lib/types";

const DESKTOP = "(min-width: 64rem)";

/** True on wide screens when the visitor has not asked for less motion: steps dim and the stage pins. */
export function useScrolly(): boolean {
  const reduced = useReducedMotion();
  const [wide, setWide] = useState(false);
  useEffect(() => {
    const mq = window.matchMedia(DESKTOP);
    const on = () => setWide(mq.matches);
    on();
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);
  return wide && !reduced;
}

/** The night-race scene: one canvas that stays pinned behind the whole story. */
export function World({ race, children }: { race: RaceData; children: ReactNode }) {
  const scrolly = useScrolly();
  return (
    <section className={`world ${scrolly ? "scrolly" : ""}`} aria-label="Guided explanation">
      <div className="world-canvas">
        <NightTrack race={race} />
        <div className="world-scrim" aria-hidden="true" />
      </div>
      <div className="world-content">{children}</div>
    </section>
  );
}

/**
 * One beat of the story. `steps` are text blocks that scroll past; the one crossing the reading band
 * becomes active and `onStep` tells the scene. `hud` is the data graphic: it pins to the bottom of the
 * screen on wide displays and sits under the text on narrow ones.
 */
export function Beat({
  id, title, steps, hud, onStep, hudHeight = "22rem",
}: {
  id: string;
  title: string;
  steps: ReactNode[];
  hud: (active: number) => ReactNode;
  onStep: (i: number) => void;
  hudHeight?: string;
}) {
  const [active, setActive] = useState(0);
  const refs = useRef<(HTMLDivElement | null)[]>([]);
  const cb = useRef(onStep);
  cb.current = onStep;
  useEffect(() => {
    const wide = window.matchMedia(DESKTOP).matches;
    const io = new IntersectionObserver(
      (entries) => {
        for (const e of entries) {
          if (!e.isIntersecting) continue;
          const i = refs.current.indexOf(e.target as HTMLDivElement);
          if (i >= 0) { setActive(i); cb.current(i); }
        }
      },
      { rootMargin: wide ? "-8% 0px -58% 0px" : "-50% 0px -25% 0px" },
    );
    refs.current.forEach((el) => el && io.observe(el));
    return () => io.disconnect();
  }, []);
  return (
    <section id={id} className="beat wrap" aria-labelledby={`${id}-h`} style={{ "--hud-h": hudHeight } as CSSProperties}>
      <div className="hud-slot">
        <div className="hud">{hud(active)}</div>
      </div>
      <div className="beat-steps">
        <h2 id={`${id}-h`} className="beat-title">{title}</h2>
        {steps.map((s, i) => (
          <div key={i} ref={(el) => { refs.current[i] = el; }} className="beat-step" data-active={active === i}>
            {s}
          </div>
        ))}
      </div>
    </section>
  );
}

/** Sets the scene when this element enters the reading band (used by the hero). */
export function useSceneOnEnter(ref: React.RefObject<HTMLElement | null>, apply: () => void) {
  const store = useScene();
  const fn = useRef(apply);
  fn.current = apply;
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const io = new IntersectionObserver(([e]) => { if (e?.isIntersecting) fn.current(); }, { rootMargin: "-30% 0px -30% 0px" });
    io.observe(el);
    return () => io.disconnect();
  }, [ref, store]);
}
