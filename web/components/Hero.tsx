"use client";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { LIVERIES, TopCar, type Livery } from "./Cars";
import { ErrorBox, Loading } from "./States";
import { PIT_D, TRACK_D } from "./Track";
import { colorOf, nameOf } from "../lib/compound";
import { useReducedMotion } from "../lib/motion";
import { gapAt, simulate, type RaceParams, type Scenario } from "../lib/undercut";
import { useSiteJson } from "../lib/useJson";

const PARAMS_ID = "2025-24";
/** Milliseconds per lap. A lap is several seconds so the stops are easy to follow. */
const SPEEDS = { Slow: 3500, Normal: 2000 } as const;
type Speed = keyof typeof SPEEDS;
/** Fixed demo inputs. These are assumptions, not fitted values. */
const SCENARIO = { laps: 12, startAge: 12, raceLap0: 14, rivalStopLap: 8, startGapS: 1.2, oldK: 1 } as const;
const DEFAULT_STOP = 4;

const mod1 = (x: number) => ((x % 1) + 1) % 1;
const behind = (g: number) => `${Math.abs(g).toFixed(1)} s ${g >= 0 ? "behind" : "ahead of"} the rival`;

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
          <Grid />
        </div>
        <div className="lg:col-span-7">
          <UndercutTool />
        </div>
      </div>
      <div className="kerb-stripe mt-12" aria-hidden="true" />
    </section>
  );
}

/** Decorative starting grid of generic cars in invented colour schemes. */
function Grid() {
  const tyres = ["#ff4d8d", "#ffb020", "#86b9ea"];
  return (
    <svg viewBox="0 0 420 270" className="mt-8 w-full" aria-hidden="true" focusable="false">
      <rect width="420" height="270" rx="6" fill="#0B0F15" />
      {LIVERIES.map((l: Livery, i) => {
        const col = i % 2, row = Math.floor(i / 2);
        const x = 100 + col * 170 + (row % 2) * 12, y = 44 + row * 80;
        return (
          <g key={i}>
            <path d={`M${x - 80} ${y + 30} H${x + 70}`} stroke="#323A47" strokeWidth="2" />
            <g transform={`translate(${x} ${y}) scale(4.2)`}>
              <TopCar livery={l} tyre={tyres[i % 3]} />
            </g>
          </g>
        );
      })}
    </svg>
  );
}

function UndercutTool() {
  const params = useSiteJson<RaceParams>(`params/${PARAMS_ID}.json`);
  if (params.error) return <ErrorBox message={params.error} />;
  if (!params.data) return <Loading what="the model for this race" />;
  return <Tool p={params.data} />;
}

function Tool({ p }: { p: RaceParams }) {
  const reduced = useReducedMotion();
  const [stop, setStop] = useState(DEFAULT_STOP);
  const [newK, setNewK] = useState(1);
  const [speed, setSpeed] = useState<Speed>("Slow");
  const [t, setT] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [said, setSaid] = useState(false);
  const raf = useRef(0);
  const tRef = useRef(0);
  const msRef = useRef<number>(SPEEDS.Slow);
  const autoplayed = useRef(false);

  const sc: Scenario = useMemo(() => ({ ...SCENARIO, newK }), [newK]);
  const out = useMemo(() => simulate(p, sc, stop), [p, sc, stop]);
  const lapRef = p.level_s + p.delta_s[sc.oldK]!;
  const end = sc.laps;
  const finalGap = out.gapS[end]!;

  const set = (v: number) => {
    tRef.current = v;
    setT(v);
  };
  const pause = useCallback(() => {
    cancelAnimationFrame(raf.current);
    setPlaying(false);
  }, []);
  const play = useCallback(
    (from: number) => {
      cancelAnimationFrame(raf.current);
      const t0 = performance.now();
      setPlaying(true);
      const step = (now: number) => {
        const u = Math.min(end, from + (now - t0) / msRef.current);
        tRef.current = u;
        setT(u);
        if (u < end) raf.current = requestAnimationFrame(step);
        else setPlaying(false);
      };
      raf.current = requestAnimationFrame(step);
    },
    [end],
  );

  // The one orchestrated moment: the scenario plays once, slowly, when the page loads.
  useEffect(() => {
    if (reduced) {
      cancelAnimationFrame(raf.current);
      setPlaying(false);
      set(end);
      return;
    }
    if (!autoplayed.current) {
      autoplayed.current = true;
      play(0);
    }
    return undefined;
  }, [reduced, play, end]);
  useEffect(() => () => cancelAnimationFrame(raf.current), []);

  // Changing an input shows the finished result at once. Press Play to watch it.
  const change = (fn: () => void) => {
    fn();
    setSaid(true);
    pause();
    set(end);
  };
  const chooseSpeed = (s: Speed) => {
    setSpeed(s);
    msRef.current = SPEEDS[s];
    if (playing) play(tRef.current);
  };
  const toggle = () => {
    if (playing) pause();
    else play(tRef.current >= end ? 0 : tRef.current);
  };
  const stepLap = () => {
    pause();
    set(Math.min(end, Math.floor(tRef.current + 1e-6) + 1));
  };

  const swing = sc.startGapS - finalGap;
  const now = gapAt(out, t);

  return (
    <div className="card" role="group" aria-labelledby="tool-title">
      <h2 id="tool-title" className="!mb-1 !mt-0 !text-2xl">Pick the lap the chaser stops</h2>
      <p className="label !mt-0">
        Model estimate for the {p.season} race at {p.circuit_name}, not a prediction.
      </p>
      <p className="label !mt-1">
        Fitted from that race: pace, tyre offsets, wear rates, pit loss. Assumed for this demo, not fitted: the chaser starts{" "}
        <span className="tnum">{sc.startGapS.toFixed(1)} s</span> behind, both cars&apos; tyres are{" "}
        <span className="tnum">{sc.startAge}</span> laps old and the rival stops on lap <span className="tnum">{sc.rivalStopLap}</span>.
        Both pay the same stop time.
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
            min={1}
            max={sc.rivalStopLap - 1}
            step={1}
            value={stop}
            aria-valuetext={`Lap ${stop}`}
            onChange={(e) => change(() => setStop(Number(e.target.value)))}
          />
          <p className="label !mt-0">Drag, or use the arrow keys. An earlier stop means more laps on fresh tyres before the rival reacts.</p>
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor="fresh" className="label">Fresh tyre</label>
          <select id="fresh" value={newK} onChange={(e) => change(() => setNewK(Number(e.target.value)))}>
            {p.compounds.map((c, i) => (
              <option key={c} value={i}>{nameOf(c)}</option>
            ))}
          </select>
        </div>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <button type="button" className="primary" onClick={toggle} disabled={reduced}>
          {playing ? "Pause" : t >= end ? "Replay" : "Play"}
        </button>
        <button type="button" onClick={stepLap} disabled={t >= end}>Step one lap</button>
        <div role="group" aria-label="Speed" className="ml-auto flex items-center gap-2">
          <span className="label">Speed</span>
          {(Object.keys(SPEEDS) as Speed[]).map((s) => (
            <button key={s} type="button" aria-pressed={speed === s} onClick={() => chooseSpeed(s)} disabled={reduced}>
              {s}
            </button>
          ))}
        </div>
      </div>

      <p className="mt-3 text-lg font-semibold" role="status" aria-live="polite" aria-atomic="true">
        {said || reduced ? (
          <>
            With the chaser stopping on lap {stop}, once both cars have stopped it is{" "}
            <span className="tnum">{behind(finalGap)}</span>. It started <span className="tnum">{behind(sc.startGapS)}</span>, so the
            stop moved it by <span className="tnum">{swing.toFixed(1)} s</span>.
          </>
        ) : (
          <>The chaser starts behind the rival. Watch the stops, or move the slider to choose when it stops.</>
        )}
      </p>
      <p className="label !mt-1">
        After lap <span className="tnum">{Math.floor(t)}</span> the chaser is <span className="tnum">{behind(now)}</span>.
      </p>
    </div>
  );
}

function Loop({
  out, t, stop, rival, oldC, newC, lapRef,
}: {
  out: ReturnType<typeof simulate>; t: number; stop: number; rival: number; oldC: string; newC: string; lapRef: number;
}) {
  const pathRef = useRef<SVGPathElement>(null);
  const [pts, setPts] = useState<{ x: number; y: number; a: number }[] | null>(null);
  useEffect(() => {
    const path = pathRef.current;
    if (!path) return;
    const len = path.getTotalLength();
    const n = 720;
    setPts(
      Array.from({ length: n }, (_, i) => {
        const l = (i / n) * len;
        const p = path.getPointAtLength(l);
        const q = path.getPointAtLength((l + 2) % len);
        return { x: p.x, y: p.y, a: (Math.atan2(q.y - p.y, q.x - p.x) * 180) / Math.PI };
      }),
    );
  }, []);
  const place = (f: number) => {
    if (!pts) return "translate(-100 -100)";
    const pt = pts[Math.floor(mod1(f) * pts.length)]!;
    return `translate(${pt.x.toFixed(1)} ${pt.y.toFixed(1)}) rotate(${pt.a.toFixed(0)}) scale(3.4)`;
  };
  const lead = mod1(t);
  const gap = gapAt(out, t);
  const chase = lead - gap / lapRef;
  const lapNow = Math.floor(t) + 1;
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
        <g transform={place(chase)}>
          <TopCar livery={LIVERIES[2]} tyre={colorOf(t >= stop ? newC : oldC)} />
        </g>
        <g transform={place(lead)}>
          <TopCar livery={LIVERIES[1]} tyre={colorOf(t >= rival ? newC : oldC)} />
        </g>
        <g fontSize="11" fill="#ECE8DF" fontWeight="600">
          <rect x="14" y="13" width="14" height="10" rx="2" fill={LIVERIES[2]!.body} />
          <text x="34" y="22">Chaser</text>
          <rect x="14" y="31" width="14" height="10" rx="2" fill={LIVERIES[1]!.body} />
          <text x="34" y="40">Rival</text>
          <text x="14" y="58">Lap {Math.min(lapNow, out.gapS.length - 1)}</text>
          {chaserPitting && <text x="14" y="76">Chaser in the pits</text>}
        </g>
      </svg>
      <GainChart out={out} stop={stop} rival={rival} t={t} />
    </div>
  );
}

/** Time gained from tyres alone (pit loss excluded, since both cars pay it). Draws up to the cars' current time. */
function GainChart({ out, stop, rival, t }: { out: ReturnType<typeof simulate>; stop: number; rival: number; t: number }) {
  const W = 480, H = 96, L = 8, R = 8, T = 10, B = 20;
  const ys = out.tyreGainS;
  const lo = Math.min(0, ...ys), hi = Math.max(0.5, ...ys);
  const n = ys.length - 1;
  const x = (i: number) => L + (i / n) * (W - L - R);
  const y = (v: number) => T + (1 - (v - lo) / (hi - lo)) * (H - T - B);
  const k = Math.min(n, Math.floor(t));
  const pts = ys.slice(0, k + 1).map((v, i) => [x(i), y(v)] as const);
  if (k < n) {
    const f = t - k;
    pts.push([x(k + f), y(ys[k]! + (ys[k + 1]! - ys[k]!) * f)] as const);
  }
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="mt-2 w-full" role="img" aria-label="Time the chaser gains from fresh tyres, lap by lap. It rises after the chaser stops and levels once the rival stops too.">
      <rect width={W} height={H} fill="#0B0F15" rx="6" />
      <line x1={L} x2={W - R} y1={y(0)} y2={y(0)} stroke="#323A47" />
      <line x1={x(stop)} x2={x(stop)} y1={T} y2={H - B} stroke="#ff8f7a" strokeDasharray="3 3" />
      <line x1={x(rival)} x2={x(rival)} y1={T} y2={H - B} stroke="#a99bf2" strokeDasharray="3 3" />
      {pts.length > 1 && <polyline points={pts.map((q) => `${q[0].toFixed(1)},${q[1].toFixed(1)}`).join(" ")} fill="none" stroke="#ECE8DF" strokeWidth="2.5" strokeLinejoin="round" />}
      <text x={x(stop) + 4} y={H - 6} fontSize="11" fill="#ff8f7a">chaser stops</text>
      <text x={x(rival) + 4} y={H - 6} fontSize="11" fill="#a99bf2">rival stops</text>
      <text x={L} y={T + 2} fontSize="11" fill="#A6A59D">time gained from tyres</text>
    </svg>
  );
}
