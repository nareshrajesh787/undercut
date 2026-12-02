"use client";
import { useEffect, useRef } from "react";
import { LIVERIES, TopCar } from "./Cars";
import { prefersReducedMotion } from "../lib/motion";

/** An invented closed circuit (not a real layout). The start line is where the path begins. */
export const TRACK_D =
  "M 210 235 L 330 235 C 380 235 415 215 420 180 C 425 145 395 130 360 128 C 330 126 320 110 335 90 " +
  "C 350 68 345 40 305 38 C 270 36 255 62 235 80 C 215 98 190 96 172 80 C 152 62 120 50 90 62 " +
  "C 55 76 45 120 70 140 C 92 158 125 150 130 172 C 135 195 100 200 70 205 C 45 210 40 235 90 235 L 210 235 Z";
/** Pit lane runs beside the start straight. */
export const PIT_D = "M 120 256 L 300 256";
const PIT_LINK = "M 120 256 L 140 238 M 300 256 L 280 238";

function smooth(a: number, b: number, x: number): number {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
}
const ease = (u: number) => 1 - Math.pow(1 - u, 3);

export interface TrackCar {
  key: string;
  code: string;
  /** grid slot behind the line; spreads the cars along the start straight */
  order: number;
  color: string;
  pit: boolean;
  selected: boolean;
  /** compound letter, used in the accessible name only */
  compound: string;
}

interface Pt {
  x: number;
  y: number;
  a: number;
}

/**
 * Track map. Each lap step drives every car once around the stylised loop. Resting spots are a
 * grid behind the line, and the pit lane holds cars whose stint ends on that lap. Spacing between
 * cars is illustrative; stints and pit laps are the real exported data.
 */
export function TrackMap({ cars, lap }: { cars: TrackCar[]; lap: number }) {
  const pathRef = useRef<SVGPathElement>(null);
  const pitRef = useRef<SVGPathElement>(null);
  const els = useRef(new Map<string, SVGGElement>());
  const prev = useRef<{ lap: number; pit: Map<string, boolean> } | null>(null);
  const raf = useRef(0);

  useEffect(() => {
    const path = pathRef.current;
    const pitPath = pitRef.current;
    if (!path || !pitPath) return;
    const len = path.getTotalLength();
    const plen = pitPath.getTotalLength();
    const at = (f: number, perp: number): Pt => {
      const l = (((f % 1) + 1) % 1) * len;
      const p = path.getPointAtLength(l);
      const q = path.getPointAtLength((l + 1) % len);
      const dx = q.x - p.x;
      const dy = q.y - p.y;
      const d = Math.hypot(dx, dy) || 1;
      return { x: p.x - (dy / d) * perp, y: p.y + (dx / d) * perp, a: (Math.atan2(dy, dx) * 180) / Math.PI };
    };
    const pitAt = (order: number): Pt => {
      const p = pitPath.getPointAtLength(plen * (0.15 + 0.7 * ((order % 11) / 10)));
      return { x: p.x, y: p.y + (order >= 11 ? -5 : 0), a: 0 };
    };
    const place = (u: number, startPit: Map<string, boolean>) => {
      for (const c of cars) {
        const g = els.current.get(c.key);
        if (!g) continue;
        const b = 1 - 0.0062 * (c.order + 1);
        const perp = c.order % 2 === 0 ? -3.2 : 3.2;
        const pitXY = pitAt(c.order);
        const S = startPit.get(c.key) ? pitXY : at(b, perp);
        const E = c.pit ? pitXY : at(b + 1, perp);
        const T = at(b + u, perp);
        const w1 = smooth(0, 0.15, u);
        const w2 = smooth(0.85, 1, u);
        const mx = S.x + (T.x - S.x) * w1;
        const my = S.y + (T.y - S.y) * w1;
        const x = mx + (E.x - mx) * w2;
        const y = my + (E.y - my) * w2;
        const a = w2 > 0.5 && c.pit ? 0 : T.a;
        g.setAttribute("transform", `translate(${x.toFixed(2)} ${y.toFixed(2)}) rotate(${a.toFixed(1)})`);
      }
    };
    cancelAnimationFrame(raf.current);
    const before = prev.current;
    const pitNow = new Map(cars.map((c) => [c.key, c.pit]));
    prev.current = { lap, pit: pitNow };
    if (!before || before.lap + 1 !== lap || prefersReducedMotion()) {
      place(1, pitNow);
      return;
    }
    const start = performance.now();
    const dur = 1300;
    const step = (now: number) => {
      const u = Math.min(1, (now - start) / dur);
      place(ease(u), before.pit);
      if (u < 1) raf.current = requestAnimationFrame(step);
    };
    raf.current = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf.current);
  }, [cars, lap]);

  return (
    <svg viewBox="0 0 480 290" className="w-full" role="img" aria-label="Stylised track map. Each dot is a driver. A ring shows the tyre compound and cars in the pit lane are stopping at the end of this lap.">
      <defs>
        <pattern id="grid" width="24" height="24" patternUnits="userSpaceOnUse">
          <path d="M24 0H0V24" fill="none" stroke="#17214a" strokeWidth="1" />
        </pattern>
      </defs>
      <rect width="480" height="290" fill="#0a1022" />
      <rect width="480" height="290" fill="url(#grid)" />
      {/* run-off, kerbs, asphalt */}
      <path d={TRACK_D} fill="none" stroke="#f4f6fb" strokeWidth="21" strokeLinejoin="round" opacity="0.9" />
      <path d={TRACK_D} fill="none" stroke="#ff3d7f" strokeWidth="21" strokeLinejoin="round" strokeDasharray="9 9" />
      <path ref={pathRef} d={TRACK_D} fill="none" stroke="#1b2350" strokeWidth="16" strokeLinejoin="round" />
      <path d={TRACK_D} fill="none" stroke="#2f3b78" strokeWidth="1.2" strokeDasharray="6 8" />
      <path d={PIT_LINK} fill="none" stroke="#2a3668" strokeWidth="5" />
      <path ref={pitRef} d={PIT_D} fill="none" stroke="#2a3668" strokeWidth="14" strokeLinecap="round" />
      <text x="210" y="279" textAnchor="middle" fontSize="9" fill="#a4aecb" letterSpacing="2">PIT LANE</text>
      <path d="M210 224 V246" stroke="#f4f6fb" strokeWidth="3" strokeDasharray="3 3" />
      {cars.map((c) => (
        <g key={c.key} ref={(el) => { if (el) els.current.set(c.key, el); else els.current.delete(c.key); }} aria-hidden="true">
          {c.selected ? (
            <g>
              <circle r="15" fill="none" stroke="#b8f23a" strokeWidth="1.5" opacity="0.8" />
              <g transform="scale(0.85)">
                <TopCar livery={LIVERIES[0]} tyre={c.color} />
              </g>
            </g>
          ) : (
            <circle r="3.1" fill={c.color} stroke="#05070f" strokeWidth="0.8" />
          )}
        </g>
      ))}
    </svg>
  );
}

/** Home hero: a few generic cars circulating the same invented loop. Decorative only. */
export function HeroTrack() {
  const pathRef = useRef<SVGPathElement>(null);
  const els = useRef<(SVGGElement | null)[]>([]);
  const SPEEDS = [0.055, 0.047, 0.04];
  const OFFSETS = [0.0, 0.42, 0.7];
  const COL = ["#ff4d8d", "#ffb020", "#86b9ea"];

  useEffect(() => {
    const path = pathRef.current;
    if (!path) return;
    const len = path.getTotalLength();
    const draw = (t: number) => {
      els.current.forEach((g, i) => {
        if (!g) return;
        const f = (((OFFSETS[i]! + SPEEDS[i]! * t) % 1) + 1) % 1;
        const p = path.getPointAtLength(f * len);
        const q = path.getPointAtLength(((f * len + 1) % len));
        const a = (Math.atan2(q.y - p.y, q.x - p.x) * 180) / Math.PI;
        g.setAttribute("transform", `translate(${p.x.toFixed(2)} ${p.y.toFixed(2)}) rotate(${a.toFixed(1)}) scale(1.35)`);
      });
    };
    if (prefersReducedMotion()) {
      draw(0);
      return;
    }
    let id = 0;
    const t0 = performance.now();
    const loop = (now: number) => {
      draw((now - t0) / 1000);
      id = requestAnimationFrame(loop);
    };
    id = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <svg viewBox="0 0 480 290" className="w-full" aria-hidden="true" focusable="false">
      <path d={TRACK_D} fill="none" stroke="#f4f6fb" strokeWidth="21" strokeLinejoin="round" opacity="0.14" />
      <path d={TRACK_D} fill="none" stroke="#ff3d7f" strokeWidth="21" strokeLinejoin="round" strokeDasharray="9 9" opacity="0.55" />
      <path ref={pathRef} d={TRACK_D} fill="none" stroke="#101a3d" strokeWidth="16" strokeLinejoin="round" />
      <path d={TRACK_D} fill="none" stroke="#b8f23a" strokeWidth="1.5" strokeDasharray="10 10" className="dash-flow" opacity="0.8" />
      <path d={PIT_D} fill="none" stroke="#17214a" strokeWidth="10" strokeLinecap="round" />
      <path d="M210 224 V246" stroke="#f4f6fb" strokeWidth="3" strokeDasharray="3 3" />
      {[0, 1, 2].map((i) => (
        <g key={i} ref={(el) => { els.current[i] = el; }}>
          <TopCar livery={LIVERIES[i % LIVERIES.length]} tyre={COL[i]} />
        </g>
      ))}
    </svg>
  );
}
