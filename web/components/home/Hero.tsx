"use client";
import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import FieldChart from "../FieldChart";
import { useScene } from "../scene/SceneContext";
import { useSceneOnEnter } from "./World";
import { colorOf, nameOf } from "../../lib/compound";
import { useReducedMotion } from "../../lib/motion";
import { compoundMix } from "../../lib/scene";
import type { RaceData } from "../../lib/types";

const LOAD_IN_MS = 4600;

/** Headline over the live scene, and the race's real stints drawn underneath it lap by lap. */
export default function Hero({ race }: { race: RaceData }) {
  const store = useScene();
  const reduced = useReducedMotion();
  const n = race.total_laps;
  const [reveal, setReveal] = useState(1);
  const [lap, setLap] = useState(n);
  const [loaded, setLoaded] = useState(false);
  const ref = useRef<HTMLElement>(null);
  const lapRef = useRef(n);
  lapRef.current = lap;

  useSceneOnEnter(ref, () => store.set({ mode: "hero", sc: 0, lap: lapRef.current + 0.5, hl: null }));

  // One orchestrated load-in: the stints draw across, lap by lap, then rest.
  useEffect(() => {
    if (reduced) {
      setReveal(1);
      setLap(n);
      setLoaded(true);
      store.set({ mode: "hero", lap: n + 0.5 });
      return;
    }
    setReveal(0);
    setLap(1);
    const t0 = performance.now();
    let raf = 0;
    const step = (now: number) => {
      const u = Math.min(1, (now - t0) / LOAD_IN_MS);
      const e = 1 - Math.pow(1 - u, 2.2);
      setReveal(e);
      const L = 1 + e * (n - 1);
      setLap(Math.floor(L));
      store.set({ mode: "hero", lap: L });
      if (u < 1) raf = requestAnimationFrame(step);
      else {
        setLoaded(true);
        setLap(n);
        store.set({ lap: n + 0.5 });
      }
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [n, reduced, store]);

  const mix = useMemo(() => compoundMix(race.drivers, lap), [race, lap]);
  const scrub = (v: number) => {
    setLoaded(true);
    setReveal(1);
    setLap(v);
    store.set({ mode: "hero", lap: v + 0.5 });
  };

  return (
    <section ref={ref} className="wrap flex min-h-[calc(100svh-4rem)] flex-col justify-between gap-8 pb-8 pt-8 lg:min-h-screen lg:pt-24" aria-labelledby="hero">
      <div className="max-w-[34rem]">
        <h1 id="hero" className="!text-[clamp(2.8rem,7.5vw,4.9rem)]">Pit earlier. Come out ahead.</h1>
        <p className="mt-4 max-w-[28rem] text-lg">
          Undercut is a race-strategy engine. It forecasts lap times, picks pit stops that hold up if a safety car comes, and files
          every forecast before the race so anyone can check the score. The engine runs in your browser.
        </p>
        <p className="mt-5 flex flex-wrap gap-x-6 gap-y-2 font-semibold">
          <a href="#undercut">See an undercut</a>
          <Link href="/replay/">Replay a race</Link>
          <Link href="/track-record/">Read the track record</Link>
        </p>
      </div>
      <div className="hud !p-3 sm:!p-4">
        <div className="mb-2 flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
          <h2 className="!m-0 !text-2xl">
            Every driver&apos;s stints, {race.season} {race.event_name}
          </h2>
          <ul className="!mt-0 flex flex-wrap gap-x-4 text-sm" aria-label="Tyre compound key">
            {["SOFT", "MEDIUM", "HARD"].map((c) => (
              <li key={c} className="flex items-center gap-1.5">
                <span aria-hidden="true" className="inline-block h-2.5 w-5 rounded-sm" style={{ background: colorOf(c) }} />
                {nameOf(c)}
              </li>
            ))}
          </ul>
        </div>
        <FieldChart race={race} lap={loaded ? lap : null} reveal={reveal} rowH={13} />
        <div className="mt-3 grid items-center gap-x-6 gap-y-2 sm:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
          <div>
            <label htmlFor="hero-lap" className="text-sm font-semibold">
              Lap <output htmlFor="hero-lap" className="tnum">{lap}</output> of {n}
            </label>
            <input
              id="hero-lap" type="range" min={1} max={n} step={1} value={lap}
              onChange={(e) => scrub(Number(e.target.value))}
              aria-valuetext={`Lap ${lap} of ${n}`}
            />
          </div>
          <div>
            <p className="label !mt-0" id="mix-l">Tyres on track at this lap</p>
            <div className="mt-1 flex h-3 gap-0.5 overflow-hidden rounded-sm" role="img" aria-labelledby="mix-l">
              {["SOFT", "MEDIUM", "HARD"].map((c) => (
                <span key={c} className="block h-full transition-[flex-grow] duration-300" style={{ flexGrow: mix[c] ?? 0, flexBasis: 0, background: colorOf(c) }} />
              ))}
            </div>
          </div>
        </div>
        <p className="fine mt-2">
          Stints and pit stops are from the race data. On the map, the order and spacing of the dots are illustrative, not gaps.
          {race.neutralizations.length === 0 ? " This race ran without a safety car." : ""}
        </p>
      </div>
    </section>
  );
}
