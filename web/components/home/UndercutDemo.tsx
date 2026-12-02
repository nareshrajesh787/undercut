"use client";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useScene } from "../scene/SceneContext";
import { ErrorBox, Loading } from "../States";
import { colorOf, nameOf } from "../../lib/compound";
import { useReducedMotion } from "../../lib/motion";
import { mod1 } from "../../lib/scene";
import { gapAt, simulate, type RaceParams, type Scenario } from "../../lib/undercut";
import { useSiteJson } from "../../lib/useJson";

const PARAMS_ID = "2025-24";
/** Milliseconds per lap. A lap is several seconds so the stops are easy to follow. */
const SPEEDS = { Slow: 3500, Normal: 2000 } as const;
type Speed = keyof typeof SPEEDS;
/** Fixed demo inputs. These are assumptions, not fitted values. */
const SCENARIO = { laps: 12, startAge: 12, raceLap0: 14, rivalStopLap: 8, startGapS: 1.2, oldK: 1 } as const;
const DEFAULT_STOP = 4;

const behind = (g: number) => `${Math.abs(g).toFixed(1)} s ${g >= 0 ? "behind" : "ahead of"} the rival`;

export default function UndercutDemo({ run }: { run: boolean }) {
  const params = useSiteJson<RaceParams>(`params/${PARAMS_ID}.json`);
  if (params.error) return <ErrorBox message={params.error} />;
  if (!params.data) return <Loading what="the model for this race" />;
  return <Tool p={params.data} run={run} />;
}

function Tool({ p, run }: { p: RaceParams; run: boolean }) {
  const store = useScene();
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
  const oldC = p.compounds[sc.oldK]!;
  const newC = p.compounds[newK]!;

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

  // The scenario plays once, slowly, the first time the beat is on screen.
  useEffect(() => {
    if (reduced) {
      cancelAnimationFrame(raf.current);
      setPlaying(false);
      set(end);
      return;
    }
    if (run && !autoplayed.current) {
      autoplayed.current = true;
      play(0);
    }
    return undefined;
  }, [reduced, play, end, run]);
  useEffect(() => () => cancelAnimationFrame(raf.current), []);

  // Put the two cars on the big map.
  const now = gapAt(out, t);
  useEffect(() => {
    const lead = mod1(t);
    store.set({
      hl: {
        lead,
        chase: mod1(lead - now / lapRef),
        leadColor: colorOf(t >= sc.rivalStopLap ? newC : oldC),
        chaseColor: colorOf(t >= stop ? newC : oldC),
        chaseInPit: Math.floor(t) + 1 === stop && t < end,
        gapLabel: `${Math.abs(now).toFixed(1)} s`,
      },
    });
  }, [t, now, stop, newC, oldC, lapRef, sc.rivalStopLap, end, store]);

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

  return (
    <div role="group" aria-labelledby="tool-title" className="grid gap-x-8 gap-y-3 lg:grid-cols-[1fr_1fr]">
      <div>
        <h3 id="tool-title" className="!mt-0 !text-xl">Pick the lap the chaser stops</h3>
        <p className="label !mt-1">
          Model estimate for the {p.season} race at {p.circuit_name}, not a prediction. Fitted from that race: pace, tyre offsets,
          wear rates, pit loss. Assumed, not fitted: the chaser starts <span className="tnum">{sc.startGapS.toFixed(1)} s</span> behind,
          both tyres are <span className="tnum">{sc.startAge}</span> laps old and the rival stops on lap{" "}
          <span className="tnum">{sc.rivalStopLap}</span>. Both pay the same stop time.
        </p>
        <div className="mt-2 grid gap-x-4 gap-y-2 sm:grid-cols-[1fr_auto]">
          <div>
            <label htmlFor="stop" className="font-semibold">
              Chaser stops on lap <output htmlFor="stop" className="tnum">{stop}</output>
            </label>
            <input
              id="stop" type="range" min={1} max={sc.rivalStopLap - 1} step={1} value={stop} aria-valuetext={`Lap ${stop}`}
              onChange={(e) => change(() => setStop(Number(e.target.value)))}
            />
          </div>
          <div className="flex flex-col gap-1">
            <label htmlFor="fresh" className="label">Fresh tyre</label>
            <select id="fresh" value={newK} onChange={(e) => change(() => setNewK(Number(e.target.value)))}>
              {p.compounds.map((c, i) => (<option key={c} value={i}>{nameOf(c)}</option>))}
            </select>
          </div>
        </div>
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <button type="button" className="primary" onClick={toggle} disabled={reduced}>
            {playing ? "Pause" : t >= end ? "Replay" : "Play"}
          </button>
          <button type="button" onClick={stepLap} disabled={t >= end}>Step one lap</button>
          <div role="group" aria-label="Speed" className="ml-auto flex items-center gap-2">
            <span className="label">Speed</span>
            {(Object.keys(SPEEDS) as Speed[]).map((s) => (
              <button key={s} type="button" aria-pressed={speed === s} onClick={() => chooseSpeed(s)} disabled={reduced}>{s}</button>
            ))}
          </div>
        </div>
      </div>
      <div>
        <GainChart out={out} stop={stop} rival={sc.rivalStopLap} t={t} />
        <p className="mt-2 font-semibold" role="status" aria-live="polite" aria-atomic="true">
          {said || reduced ? (
            <>
              Stopping on lap {stop}, the chaser ends up <span className="tnum">{behind(finalGap)}</span>. It started{" "}
              <span className="tnum">{behind(sc.startGapS)}</span>, so the stop moved it by <span className="tnum">{swing.toFixed(1)} s</span>.
            </>
          ) : (
            <>The chaser starts behind the rival. Watch the stops, or move the slider to choose when it stops.</>
          )}
        </p>
        <p className="label !mt-1">
          After lap <span className="tnum">{Math.floor(t)}</span> the chaser is <span className="tnum">{behind(now)}</span>.
        </p>
      </div>
    </div>
  );
}

/** Time gained from tyres alone (pit loss excluded, since both cars pay it), drawn up to the cars' current time. */
function GainChart({ out, stop, rival, t }: { out: ReturnType<typeof simulate>; stop: number; rival: number; t: number }) {
  const W = 480, H = 110, L = 8, R = 8, T = 14, B = 22;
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
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="Time the chaser gains from fresh tyres, lap by lap. It rises after the chaser stops and levels once the rival stops too.">
      <line x1={L} x2={W - R} y1={y(0)} y2={y(0)} stroke="#323A47" />
      <line x1={x(stop)} x2={x(stop)} y1={T} y2={H - B} stroke="#ff8f7a" strokeDasharray="3 3" />
      <line x1={x(rival)} x2={x(rival)} y1={T} y2={H - B} stroke="#a99bf2" strokeDasharray="3 3" />
      {pts.length > 1 && <polyline points={pts.map((q) => `${q[0].toFixed(1)},${q[1].toFixed(1)}`).join(" ")} fill="none" stroke="#ECE8DF" strokeWidth="2.5" strokeLinejoin="round" />}
      <text x={x(stop) + 4} y={H - 6} fontSize="13" fill="#ff8f7a">chaser stops</text>
      <text x={x(rival) + 4} y={H - 6} fontSize="13" fill="#a99bf2">rival stops</text>
      <text x={L} y={T - 2} fontSize="13" fill="#A6A59D">time gained from tyres</text>
    </svg>
  );
}
