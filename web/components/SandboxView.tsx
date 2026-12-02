"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import { Empty, ErrorBox, Loading } from "./States";
import { colorOf, INK_ON_FILL, letterOf, nameOf } from "../lib/compound";
import { EngineClient } from "../lib/engine/client";
import type { SandboxParams, SandboxResult } from "../lib/engine/sandbox";
import type { RaceIndexEntry } from "../lib/types";
import { useSiteJson } from "../lib/useJson";

interface StopRow {
  key: number;
  lap: number;
  compound: number;
}
const N_SCENARIOS = 2000;
const SEED = 2026;

function mmss(s: number): string {
  const m = Math.floor(s / 60);
  return `${m}:${(s - m * 60).toFixed(1).padStart(4, "0")}`;
}
const median = (xs: number[]) => {
  const s = [...xs].sort((a, b) => a - b);
  return s[Math.floor(s.length / 2)] ?? 0;
};

/** Radio-style compound picker built from chips. */
function CompoundPicker({ compounds, value, onChange, label }: { compounds: string[]; value: number; onChange: (i: number) => void; label: string }) {
  return (
    <div role="radiogroup" aria-label={label} className="flex flex-wrap gap-2">
      {compounds.map((c, i) => (
        <button
          key={c}
          type="button"
          role="radio"
          aria-checked={value === i}
          onClick={() => onChange(i)}
          className="!min-h-10 !px-2"
          style={value === i ? { background: colorOf(c), color: INK_ON_FILL, borderColor: colorOf(c) } : undefined}
        >
          <span className="inline-flex items-center gap-1.5">
            <span className="chip-dot !h-5 !w-5 !text-[0.65rem]" style={value === i ? { background: INK_ON_FILL, color: colorOf(c) } : { background: colorOf(c), color: INK_ON_FILL }}>{letterOf(c)}</span>
            {nameOf(c)}
          </span>
        </button>
      ))}
    </div>
  );
}

/** Strategy wall timeline: stints by compound, stop markers can be dragged (steppers below do the same by keyboard). */
function Timeline({ p, start, stops, onMove }: { p: SandboxParams; start: number; stops: StopRow[]; onMove: (key: number, lap: number) => void }) {
  const ref = useRef<HTMLDivElement>(null);
  const drag = useRef<number | null>(null);
  const sorted = [...stops].sort((a, b) => a.lap - b.lap);
  const total = p.total_laps;
  const segs = sorted.reduce<{ from: number; to: number; c: number }[]>((acc, s, i) => {
    const from = i === 0 ? 1 : sorted[i - 1]!.lap;
    acc.push({ from, to: s.lap, c: i === 0 ? start : sorted[i - 1]!.compound });
    return acc;
  }, []);
  const lastFrom = sorted.length ? sorted[sorted.length - 1]!.lap : 1;
  segs.push({ from: lastFrom, to: total + 1, c: sorted.length ? sorted[sorted.length - 1]!.compound : start });
  const pct = (lap: number) => ((lap - 1) / total) * 100;
  const lapAt = (clientX: number) => {
    const r = ref.current!.getBoundingClientRect();
    return Math.min(total, Math.max(2, Math.round(1 + ((clientX - r.left) / r.width) * total)));
  };
  return (
    <div className="select-none px-3 pb-2 pt-6">
      <div ref={ref} className="relative h-12 rounded-lg bg-raise"
        onPointerMove={(e) => { if (drag.current !== null) onMove(drag.current, lapAt(e.clientX)); }}
        onPointerUp={() => { drag.current = null; }}
        onPointerCancel={() => { drag.current = null; }}
        style={{ touchAction: "none" }}>
        {segs.map((s, i) => (
          <div key={i} className="absolute inset-y-0 grid place-items-center overflow-hidden font-extrabold transition-all duration-300"
            style={{ left: `${pct(s.from)}%`, width: `${pct(s.to) - pct(s.from)}%`, background: colorOf(p.compounds[s.c] ?? ""), color: INK_ON_FILL,
              borderRadius: i === 0 ? "0.5rem 0 0 0.5rem" : i === segs.length - 1 ? "0 0.5rem 0.5rem 0" : 0 }}>
            {pct(s.to) - pct(s.from) > 7 ? letterOf(p.compounds[s.c] ?? "") : ""}
          </div>
        ))}
        {sorted.map((s) => (
          <div key={s.key} aria-hidden="true"
            onPointerDown={(e) => { (e.target as HTMLElement).setPointerCapture(e.pointerId); drag.current = s.key; }}
            className="absolute -top-3 bottom-0 z-10 w-5 -translate-x-1/2 cursor-ew-resize"
            style={{ left: `${pct(s.lap)}%` }}>
            <div className="mx-auto h-full w-1 bg-[#F7F5F0]" />
            <div className="absolute -top-0.5 left-1/2 h-3 w-3 -translate-x-1/2 rotate-45 bg-accent" />
          </div>
        ))}
      </div>
      <div className="mt-1 flex justify-between text-xs text-muted"><span>Start</span><span>Drag a marker to move its stop</span><span>Flag</span></div>
    </div>
  );
}


/** One plan as a stint bar: compound by lap range, with the stop laps written out. */
function PlanRow({ label, p, start, stops, medianS, tone }: {
  label: string; p: SandboxParams; start: number; stops: { lap: number; compound: number }[]; medianS: number; tone: string;
}) {
  const sorted = [...stops].sort((a, b) => a.lap - b.lap);
  const segs = [{ from: 1, to: (sorted[0]?.lap ?? p.total_laps + 1), c: start }, ...sorted.map((s, i) => ({ from: s.lap, to: sorted[i + 1]?.lap ?? p.total_laps + 1, c: s.compound }))];
  const total = p.total_laps;
  return (
    <div className="grid items-center gap-x-4 gap-y-1 sm:grid-cols-[8rem_1fr_6.5rem]">
      <span className="font-semibold" style={{ color: tone }}>{label}</span>
      <div className="flex h-7 overflow-hidden rounded-md" role="img"
        aria-label={`${label}: ${segs.map((g) => `${nameOf(p.compounds[g.c] ?? "")} from lap ${g.from}`).join(", then ")}`}>
        {segs.map((g, i) => (
          <span key={i} className="grid place-items-center text-xs font-extrabold" style={{ width: `${((g.to - g.from) / total) * 100}%`, background: colorOf(p.compounds[g.c] ?? ""), color: INK_ON_FILL, boxShadow: i > 0 ? "inset 2px 0 0 #10141b" : undefined }}>
            {(g.to - g.from) / total > 0.08 ? letterOf(p.compounds[g.c] ?? "") : ""}
          </span>
        ))}
      </div>
      <span className="tnum text-right font-semibold">{mmss(medianS)}</span>
    </div>
  );
}

function Dial({ value }: { value: number }) {
  const len = Math.PI * 80;
  const v = Math.min(1, Math.max(0, value));
  return (
    <svg viewBox="0 0 200 118" className="mx-auto w-full max-w-xs" role="img" aria-label={`Probability your plan is fastest: ${(v * 100).toFixed(1)} per cent`}>
      <path d="M20 100 A80 80 0 0 1 180 100" fill="none" stroke="#1F2631" strokeWidth="16" strokeLinecap="round" />
      <path d="M20 100 A80 80 0 0 1 180 100" fill="none" stroke="url(#dial)" strokeWidth="16" strokeLinecap="round"
        strokeDasharray={len} strokeDashoffset={len * (1 - v)} style={{ transition: "stroke-dashoffset 0.9s cubic-bezier(0.2,0.7,0.2,1)" }} />
      <defs>
        <linearGradient id="dial" x1="0" x2="1"><stop offset="0" stopColor="#a99bf2" /><stop offset="1" stopColor="#5ccfb4" /></linearGradient>
      </defs>
      <text x="100" y="92" textAnchor="middle" fontSize="34" fontWeight="800" fill="#ECE8DF">{(v * 100).toFixed(1)}%</text>
      <text x="100" y="112" textAnchor="middle" fontSize="10" fill="#A6A59D">your plan is fastest</text>
    </svg>
  );
}

function Histogram({ a, b, label }: { a: number[]; b: number[]; label: string }) {
  const all = [...a, ...b];
  const lo = Math.min(...all);
  const hi = Math.max(...all);
  const bins = 30;
  const W = 420;
  const H = 170;
  const bin = (xs: number[]) => {
    const h = new Array<number>(bins).fill(0);
    for (const v of xs) h[Math.min(bins - 1, Math.floor(((v - lo) / Math.max(hi - lo, 1e-9)) * bins))]! += 1;
    return h;
  };
  const ha = bin(a);
  const hb = bin(b);
  const top = Math.max(...ha, ...hb, 1);
  const bw = (W - 20) / bins;
  const xOf = (v: number) => 10 + ((v - lo) / Math.max(hi - lo, 1e-9)) * (W - 20);
  const bars = (h: number[], color: string, off: number) =>
    h.map((v, i) => (
      <rect key={i} x={10 + i * bw + off} y={H - 24 - (v / top) * (H - 50)} width={bw / 2 - 0.5} height={(v / top) * (H - 50)} rx={1.5} fill={color} />
    ));
  const mu = median(a);
  const mo = median(b);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" className="w-full" aria-label={label}>
      <rect width={W} height={H} fill="#0B0F15" />
      {bars(ha, "#5ccfb4", 0)}
      {bars(hb, "#a99bf2", bw / 2)}
      <line x1={xOf(mo)} x2={xOf(mo)} y1={22} y2={H - 24} stroke="#a99bf2" strokeWidth={2} strokeDasharray="4 3" />
      <path d={`M${xOf(mo) - 5} 12 h10 l-5 9 z`} fill="#a99bf2" />
      <line x1={xOf(mu)} x2={xOf(mu)} y1={22} y2={H - 24} stroke="#5ccfb4" strokeWidth={2} />
      <path d={`M${xOf(mu) - 5} 12 h10 l-5 9 z`} fill="#5ccfb4" />
      <text x={10} y={H - 7} fontSize={11} fill="#A6A59D">{mmss(lo)}</text>
      <text x={W - 10} y={H - 7} textAnchor="end" fontSize={11} fill="#A6A59D">{mmss(hi)}</text>
      <text x={W / 2} y={H - 7} textAnchor="middle" fontSize={11} fill="#A6A59D">optimal median {mmss(mo)}</text>
    </svg>
  );
}

function Trace({ trace, label }: { trace: number[]; label: string }) {
  const W = 420;
  const H = 170;
  const lo = Math.min(...trace);
  const hi = Math.max(...trace);
  const pts = trace.map((v, i) => `${10 + (i / Math.max(trace.length - 1, 1)) * (W - 20)},${H - 26 - ((v - lo) / Math.max(hi - lo, 1e-9)) * (H - 50)}`);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" className="w-full" aria-label={label}>
      <rect width={W} height={H} fill="#0B0F15" />
      <polyline points={pts.join(" ")} fill="none" stroke="#5ccfb4" strokeWidth={2} strokeLinejoin="round" />
      <text x={10} y={H - 7} fontSize={11} fill="#A6A59D">lap 1</text>
      <text x={W - 10} y={H - 7} textAnchor="end" fontSize={11} fill="#A6A59D">lap {trace.length}</text>
      <text x={12} y={14} fontSize={11} fill="#A6A59D">{hi.toFixed(1)} s</text>
    </svg>
  );
}

export default function SandboxView() {
  const index = useSiteJson<{ races: RaceIndexEntry[] }>("races/index.json");
  const [raceId, setRaceId] = useState<string | null>(null);
  const params = useSiteJson<SandboxParams>(raceId ? `params/${raceId}.json` : null);
  const [start, setStart] = useState(0);
  const [stops, setStops] = useState<StopRow[]>([]);
  const keySeq = useRef(1);
  const [result, setResult] = useState<SandboxResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const client = useRef<EngineClient | null>(null);
  const runId = useRef(0);

  useEffect(() => {
    if (index.data && raceId === null) setRaceId(index.data.races[0]?.id ?? null);
  }, [index.data, raceId]);

  useEffect(() => {
    const p = params.data;
    if (!p) return;
    setStart(0);
    setStops([{ key: keySeq.current++, lap: Math.round(p.total_laps / 2), compound: Math.min(2, p.compounds.length - 1) }]);
    setResult(null);
  }, [params.data]);

  useEffect(() => {
    return () => client.current?.terminate();
  }, []);

  useEffect(() => {
    const p = params.data;
    if (!p) return;
    const id = ++runId.current;
    const t = setTimeout(() => {
      try {
        client.current ??= new EngineClient();
      } catch (e) {
        setErr(`The engine worker could not start. ${String(e)}`);
        return;
      }
      setBusy(true);
      setErr(null);
      client.current
        .run({
          params: p,
          startCompound: start,
          stops: stops.map((s) => ({ lap: s.lap, compound: s.compound })),
          nScenarios: N_SCENARIOS,
          seed: SEED,
        })
        .then((r) => id === runId.current && (setResult(r), setBusy(false)))
        .catch((e: unknown) => id === runId.current && (setErr(String(e)), setBusy(false)));
    }, 250);
    return () => clearTimeout(t);
  }, [params.data, start, stops]);

  const p = params.data;
  const upd = (key: number, patch: Partial<StopRow>) => setStops((s) => s.map((r) => (r.key === key ? { ...r, ...patch } : r)));
  const setLap = (key: number, lap: number) => {
    if (!p) return;
    upd(key, { lap: Math.min(p.total_laps, Math.max(2, lap)) });
  };
  const moveMarker = useMemo(() => setLap, [p]); // eslint-disable-line react-hooks/exhaustive-deps

  if (index.error) return <ErrorBox message={index.error} />;
  if (index.loading || !index.data) return <Loading what="race list" />;
  if (index.data.races.length === 0) return <Empty>No races have been exported yet.</Empty>;

  return (
    <div className="wrap pb-16">
      <div className="card flex flex-wrap items-end gap-4">
        <div className="flex flex-col gap-1">
          <label htmlFor="srace" className="text-sm font-semibold text-muted">Race</label>
          <select id="srace" value={raceId ?? ""} onChange={(e) => setRaceId(e.target.value)}>
            {index.data.races.map((r) => (
              <option key={r.id} value={r.id}>{r.season} {r.event_name}</option>
            ))}
          </select>
        </div>
        {p && (
          <div className="flex flex-col gap-1">
            <span id="start-lbl" className="text-sm font-semibold text-muted">Starting tyre</span>
            <CompoundPicker compounds={p.compounds} value={start} onChange={setStart} label="Starting tyre" />
          </div>
        )}
      </div>
      {params.error && <div className="mt-4"><ErrorBox message={params.error} /></div>}
      {params.loading && <div className="mt-4"><Loading what="race parameters" /></div>}

      {p && (
        <>
          <h2>Strategy wall</h2>
          <p className="text-sm text-muted">Each stop is a pit at the start of a lap, for a new set of the chosen compound.</p>
          <div className="card mt-3 !p-0 pt-2">
            <Timeline p={p} start={start} stops={stops} onMove={moveMarker} />
          </div>
          <ul className="!mt-3 grid gap-3 md:grid-cols-2">
            {stops.map((s, i) => (
              <li key={s.key} className="border-t border-line pt-3 !max-w-none">
                <div className="flex items-center justify-between">
                  <span className="label">Stop {i + 1}</span>
                  <button type="button" className="!min-h-9" onClick={() => setStops((all) => all.filter((r) => r.key !== s.key))}>
                    Remove stop {i + 1}
                  </button>
                </div>
                <div className="mt-2 flex items-end gap-2">
                  <div className="flex flex-col gap-1">
                    <label htmlFor={`lap-${s.key}`} className="text-sm font-semibold text-muted">Stop {i + 1} lap</label>
                    <div className="flex items-center gap-1">
                      <button type="button" aria-label={`Stop ${i + 1} one lap earlier`} onClick={() => setLap(s.key, s.lap - 1)}>-</button>
                      <input id={`lap-${s.key}`} type="number" min={2} max={p.total_laps} value={s.lap} className="w-20 text-center"
                        onChange={(e) => upd(s.key, { lap: Number(e.target.value) })} />
                      <button type="button" aria-label={`Stop ${i + 1} one lap later`} onClick={() => setLap(s.key, s.lap + 1)}>+</button>
                    </div>
                  </div>
                </div>
                <div className="mt-3">
                  <CompoundPicker compounds={p.compounds} value={s.compound} onChange={(c) => upd(s.key, { compound: c })} label={`Stop ${i + 1} tyre`} />
                </div>
              </li>
            ))}
          </ul>
          <div className="mt-3">
            <button type="button" className="primary" disabled={stops.length >= 4}
              onClick={() => setStops((s) => [...s, { key: keySeq.current++, lap: Math.round(p.total_laps * 0.7), compound: 1 }])}>
              Add stop
            </button>
          </div>

          {err && <div className="mt-4"><ErrorBox message={err} /></div>}
          {!result && !err && <div className="mt-4"><Loading what="engine results" /></div>}
          {result && (
            <div aria-live="polite" aria-busy={busy} style={{ opacity: busy ? 0.65 : 1, transition: "opacity 0.2s" }}>
              {!result.valid && <p role="alert" className="mt-4 text-danger">{result.reason}</p>}
              <h2>Your plan against the optimal policy</h2>
              <p className="mt-1 inline-block rounded border border-line px-2 py-0.5 text-sm text-muted">Model estimate, not a measured outcome</p>
              <p className="text-sm text-muted">
                {N_SCENARIOS} simulated safety-car scenarios with a fixed seed. Both plans race the same scenarios. The bars are stints; the time is the median finish.
              </p>
              <div className="card mt-3 flex flex-col gap-3">
                <PlanRow label="Your plan" p={p} start={start} stops={stops} medianS={result.userP50S} tone="#5ccfb4" />
                <PlanRow label="Optimal policy" p={p} start={start} stops={result.optimalPlan} medianS={median(result.optimalTimesS)} tone="#a99bf2" />
                <p className="label !mt-0">The optimal bar shows its green-flag plan. In a race with a safety car it changes its stops, which is where its edge comes from.</p>
              </div>
              <div className="mt-3 grid gap-4 lg:grid-cols-[1fr_1.4fr]">
                <div className="card pt-6 text-center">
                  <p className="!mt-0 font-bold">Probability your plan beats the optimal policy</p>
                  <Dial value={result.probUserFastest} />
                  <p className="sr-only">{(result.probUserFastest * 100).toFixed(1)} per cent</p>
                </div>
                <dl className="grid gap-3 sm:grid-cols-2">
                  <div className="border-t border-line pt-3 !max-w-none">
                    <dt className="text-sm text-muted">Mean gap to optimal policy</dt>
                    <dd className="stat-num mt-1 text-5xl text-violet">{result.gapToOptimalS.toFixed(1)} <span className="text-xl text-ink">s</span></dd>
                  </div>
                  <div className="border-t border-line pt-3 !max-w-none">
                    <dt className="text-sm text-muted">Value of reacting to a safety car</dt>
                    <dd className="stat-num mt-1 text-5xl text-teal">{result.scOptionValueS.toFixed(1)} <span className="text-xl text-ink">s</span></dd>
                  </div>
                  <div className="border-t border-line pt-3 sm:col-span-2">
                    <dt className="text-sm text-muted">Your finish time, 10th, 50th, 90th percentile</dt>
                    <dd className="stat-num mt-1 text-3xl">{mmss(result.userP10S)} / {mmss(result.userP50S)} / {mmss(result.userP90S)}</dd>
                  </div>
                </dl>
              </div>
              <div className="mt-4 grid gap-4 sm:grid-cols-2">
                <figure>
                  <figcaption className="mb-1 text-sm font-semibold">Finishing time: your plan (teal) against optimal policy (violet)</figcaption>
                  <div className="overflow-hidden rounded-xl border border-line">
                    <Histogram a={result.userTimesS} b={result.optimalTimesS} label="Histogram of simulated finishing times for your plan and the optimal policy, with median markers" />
                  </div>
                </figure>
                <figure>
                  <figcaption className="mb-1 text-sm font-semibold">Lap trace, green flag, your plan</figcaption>
                  <div className="overflow-hidden rounded-xl border border-line"><Trace trace={result.lapTrace} label="Lap time by lap for your plan under green flag" /></div>
                </figure>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
