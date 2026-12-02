"use client";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { LIVERIES, TopCar } from "./Cars";
import { ErrorBox, Loading } from "./States";
import { PIT_D, TRACK_D } from "./Track";
import { colorOf, nameOf } from "../lib/compound";
import { useReducedMotion } from "../lib/motion";
import { gapAt, simulate, type RaceParams, type Scenario } from "../lib/undercut";
import { useSiteJson } from "../lib/useJson";

const PARAMS_ID = "2025-24";
const LAP_MS = 420;
const SCENARIO = { laps: 16, startAge: 12, raceLap0: 14, rivalStopLap: 10, startGapS: 1.2, oldK: 1 } as const;
const FIRST_STOP = 1;
const DEFAULT_STOP = 6;

const mod1 = (x: number) => ((x % 1) + 1) % 1;
const sgn = (x: number) => (x >= 0 ? "+" : "-");

export default function Hero() {
  return (
    <section aria-labelledby="hero" className="pb-2">
      <div className="grid gap-x-10 gap-y-8 pt-4 lg:grid-cols-12">
        <div className="lg:col-span-5">
          <h1 id="hero">Pit earlier. Come out ahead.</h1>
          <p className="mt-6 text-lg">
            Undercut is a race-strategy engine. It forecasts lap times, picks pit stops that hold up if a safety car comes, and
            publishes every forecast before the race so anyone can check the score afterwards. The engine runs in your browser.
          </p>
          <p className="mt-4 flex flex-wrap gap-x-6 gap-y-2 font-semibold">
            <Link href="/replay/">Replay a race</Link>
            <Link href="/sandbox/">Plan a pit stop</Link>
            <Link href="/track-record/">Read the track record</Link>
          </p>
        </div>
        <div className="lg:col-span-7">
          <UndercutTool />
        </div>
      </div>
      <div className="kerb-stripe mt-12" aria-hidden="true" />
    </section>
  );
}

function UndercutTool() {
  const params = useSiteJson<RaceParams>(`params/${PARAMS_ID}.json`);
  if (params.error)
    return <ErrorBox message={params.error} />;
  if (!params.data) return <Loading what="the model for this race" />;
  return <Tool p={params.data} />;
}

function Tool({ p }: { p: RaceParams }) {
  const reduced = useReducedMotion();
  const [stop, setStop] = useState(DEFAULT_STOP);
  const [newK, setNewK] = useState(1);
  const [t, setT] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [said, setSaid] = useState(false);
  const raf = useRef(0);

  const sc: Scenario = useMemo(() => ({ ...SCENARIO, newK }), [newK]);
  const out = useMemo(() => simulate(p, sc, stop), [p, sc, stop]);
  const lapRef = p.level_s + p.delta_s[sc.oldK]!;
  const end = sc.laps;
  const finalGap = out.gapS[end]!;

  const play = useCallback(() => {
    cancelAnimationFrame(raf.current);
    const t0 = performance.now();
    setPlaying(true);
    const step = (now: number) => {
      const u = Math.min(end, (now - t0) / LAP_MS);
      setT(u);
      if (u < end) raf.current = requestAnimationFrame(step);
      else setPlaying(false);
    };
    raf.current = requestAnimationFrame(step);
  }, [end]);

  // The one orchestrated moment: the scenario plays once when the page loads.
  useEffect(() => {
    if (reduced) {
      setT(end);
      return;
    }
    play();
    return () => cancelAnimationFrame(raf.current);
  }, [reduced, play, end]);

  const change = (fn: () => void) => {
    fn();
    setSaid(true);
    if (reduced) {
      cancelAnimationFrame(raf.current);
      setPlaying(false);
      setT(end);
    }
  };
  // restart the replay whenever the user changes an input (and motion is allowed)
  const first = useRef(true);
  useEffect(() => {
    if (first.current) {
      first.current = false;
      return;
    }
    if (!reduced) play();
  }, [stop, newK, reduced, play]);

  const gainS = sc.startGapS - finalGap;
  const ahead = finalGap < 0;

  return (
    <div className="card" aria-labelledby="tool-title">
      <h2 id="tool-title" className="!mb-1 !mt-0 !text-2xl">Pick the lap the chaser stops</h2>
      <p className="label !mt-0">
        Model estimate for the {p.season} race at {p.circuit_name}, not a prediction. Both cars start on worn tyres and the rival
        stops on lap {sc.rivalStopLap}. Each stop costs the same.
      </p>

      <Loop out={out} t={t} stop={stop} rival={sc.rivalStopLap} oldC={p.compounds[sc.oldK]!} newC={p.compounds[newK]!} lapRef={lapRef} />

      <div className="mt-3 grid gap-x-6 gap-y-3 sm:grid-cols-[1fr_auto]">
        <div>
          <label htmlFor="stop" className="font-semibold">
            Chaser stops on lap <output htmlFor="stop" className="tnum">{stop}</output>
          </label>
          <input
            id="stop"
            type="range"
            min={FIRST_STOP}
            max={sc.rivalStopLap - 1}
            step={1}
            value={stop}
            aria-valuetext={`Lap ${stop}`}
            onChange={(e) => change(() => setStop(Number(e.target.value)))}
          />
          <p className="label !mt-0">Drag, or use the arrow keys. Earlier means more laps on fresh tyres before the rival reacts.</p>
        </div>
        <div className="flex flex-wrap items-end gap-3">
          <div className="flex flex-col gap-1">
            <label htmlFor="fresh" className="label">Fresh tyre</label>
            <select id="fresh" value={newK} onChange={(e) => change(() => setNewK(Number(e.target.value)))}>
              {p.compounds.map((c, i) => (
                <option key={c} value={i}>{nameOf(c)}</option>
              ))}
            </select>
          </div>
          <button type="button" onClick={() => play()} disabled={playing || reduced} aria-label="Replay the stops">
            Replay
          </button>
        </div>
      </div>

      <p className="mt-3 text-lg font-semibold" role="status" aria-live="polite" aria-atomic="true">
        {said || reduced ? (
          <>
            Stopping on lap {stop}, the chaser comes out of the rival&apos;s stop{" "}
            <span className="tnum">{Math.abs(finalGap).toFixed(1)} s</span> {ahead ? "ahead" : "behind"}, a swing of{" "}
            <span className="tnum">{gainS.toFixed(1)} s</span> from the starting gap.
          </>
        ) : (
          <>The chaser starts behind the rival. Move the slider to choose when it stops.</>
        )}
      </p>
      <p className="label !mt-1">Gap after lap <span className="tnum">{Math.floor(t)}</span>: <span className="tnum">{sgn(gapAt(out, t))}{Math.abs(gapAt(out, t)).toFixed(1)} s</span> (plus means the chaser is behind).</p>
    </div>
  );
}

function Loop({
  out, t, stop, rival, oldC, newC, lapRef,
}: {
  out: ReturnType<typeof simulate>; t: number; stop: number; rival: number; oldC: string; newC: string; lapRef: number;
}) {
  const pathRef = useRef<SVGPathElement>(null);
  const [geo, setGeo] = useState<{ pts: { x: number; y: number; a: number }[] } | null>(null);
  useEffect(() => {
    const path = pathRef.current;
    if (!path) return;
    const len = path.getTotalLength();
    const n = 360;
    const pts = Array.from({ length: n }, (_, i) => {
      const l = (i / n) * len;
      const p = path.getPointAtLength(l);
      const q = path.getPointAtLength((l + 2) % len);
      return { x: p.x, y: p.y, a: (Math.atan2(q.y - p.y, q.x - p.x) * 180) / Math.PI };
    });
    setGeo({ pts });
  }, []);
  const place = (f: number) => {
    if (!geo) return "translate(-100 -100)";
    const pt = geo.pts[Math.floor(mod1(f) * geo.pts.length)]!;
    return `translate(${pt.x.toFixed(1)} ${pt.y.toFixed(1)}) rotate(${pt.a.toFixed(0)}) scale(2.7)`;
  };
  const lead = mod1(t);
  const gap = gapAt(out, t);
  const chase = lead - gap / lapRef;
  const lapNow = Math.min(out.gapS.length - 1, Math.floor(t) + 1);
  const rivalNew = t >= rival;
  const chaserNew = t >= stop;
  const chaserPitting = lapNow === stop && t < out.gapS.length - 1;

  return (
    <div>
      <svg
        viewBox="0 0 480 290"
        className="mt-3 w-full"
        role="img"
        aria-label="Two generic race cars on a stylised loop. The chaser car follows the rival and fits fresh tyres on the lap you choose."
      >
        <rect width="480" height="290" fill="#0B0F15" rx="6" />
        <path d={TRACK_D} fill="none" stroke="#F7F5F0" strokeWidth="21" strokeLinejoin="round" opacity="0.9" />
        <path d={TRACK_D} fill="none" stroke="#C8233B" strokeWidth="21" strokeLinejoin="round" strokeDasharray="9 9" />
        <path ref={pathRef} d={TRACK_D} fill="none" stroke="#262d38" strokeWidth="16" strokeLinejoin="round" />
        <path d={PIT_D} fill="none" stroke="#323A47" strokeWidth="10" strokeLinecap="round" />
        <path d="M210 224 V246" stroke="#F7F5F0" strokeWidth="3" strokeDasharray="3 3" />
        <g transform={place(chase)} data-car="chaser">
          <TopCar livery={LIVERIES[0]} tyre={colorOf(chaserNew ? newC : oldC)} />
        </g>
        <g transform={place(lead)} data-car="rival">
          <TopCar livery={LIVERIES[1]} tyre={colorOf(rivalNew ? newC : oldC)} />
        </g>
        <g fontSize="11" fill="#ECE8DF" fontWeight="600">
          <text x="14" y="22">Chaser</text>
          <rect x="62" y="13" width="14" height="10" rx="2" fill={LIVERIES[0]!.body} />
          <text x="14" y="40">Rival</text>
          <rect x="62" y="31" width="14" height="10" rx="2" fill={LIVERIES[1]!.body} />
          {chaserPitting && <text x="14" y="58" fill="#ECE8DF">Chaser in the pits</text>}
        </g>
      </svg>
      <GainChart out={out} stop={stop} rival={rival} t={t} />
    </div>
  );
}

/** Time gained from tyres alone (pit loss excluded, since both cars pay it). */
function GainChart({ out, stop, rival, t }: { out: ReturnType<typeof simulate>; stop: number; rival: number; t: number }) {
  const W = 480, H = 96, L = 8, R = 8, T = 10, B = 20;
  const ys = out.tyreGainS;
  const lo = Math.min(0, ...ys), hi = Math.max(0.5, ...ys);
  const n = ys.length - 1;
  const x = (i: number) => L + (i / n) * (W - L - R);
  const y = (v: number) => T + (1 - (v - lo) / (hi - lo)) * (H - T - B);
  const shown = Math.floor(t);
  const pts = ys.slice(0, shown + 1).map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="mt-2 w-full" role="img" aria-label="Time the chaser gains from fresh tyres, lap by lap. It rises after the chaser stops and levels once the rival stops too.">
      <rect width={W} height={H} fill="#0B0F15" rx="6" />
      <line x1={L} x2={W - R} y1={y(0)} y2={y(0)} stroke="#323A47" />
      <line x1={x(stop)} x2={x(stop)} y1={T} y2={H - B} stroke="#5ccfb4" strokeDasharray="3 3" />
      <line x1={x(rival)} x2={x(rival)} y1={T} y2={H - B} stroke="#a99bf2" strokeDasharray="3 3" />
      {shown > 0 && <polyline points={pts} fill="none" stroke="#ECE8DF" strokeWidth="2.5" strokeLinejoin="round" />}
      <text x={x(stop) + 4} y={H - 6} fontSize="11" fill="#5ccfb4">chaser stops</text>
      <text x={x(rival) + 4} y={H - 6} fontSize="11" fill="#a99bf2">rival stops</text>
      <text x={L} y={T + 2} fontSize="11" fill="#A6A59D">time gained from tyres</text>
    </svg>
  );
}
