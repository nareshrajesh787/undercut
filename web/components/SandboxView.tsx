"use client";
import { useEffect, useRef, useState } from "react";
import { Empty, ErrorBox, Loading } from "./States";
import { colorOf } from "../lib/compound";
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

function Histogram({ a, b, label }: { a: number[]; b: number[]; label: string }) {
  const all = [...a, ...b];
  const lo = Math.min(...all);
  const hi = Math.max(...all);
  const bins = 30;
  const W = 400;
  const H = 140;
  const bin = (xs: number[]) => {
    const h = new Array<number>(bins).fill(0);
    for (const v of xs) h[Math.min(bins - 1, Math.floor(((v - lo) / Math.max(hi - lo, 1e-9)) * bins))]! += 1;
    return h;
  };
  const ha = bin(a);
  const hb = bin(b);
  const top = Math.max(...ha, ...hb, 1);
  const bw = (W - 20) / bins;
  const bars = (h: number[], color: string, off: number) =>
    h.map((v, i) => (
      <rect key={i} x={10 + i * bw + off} y={H - 20 - (v / top) * (H - 30)} width={bw / 2 - 0.5} height={(v / top) * (H - 30)} fill={color} />
    ));
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" className="w-full" aria-label={label}>
      <rect width={W} height={H} fill="#fff" />
      {bars(ha, "#0f766e", 0)}
      {bars(hb, "#57534e", bw / 2)}
      <text x={10} y={H - 5} fontSize={10} fill="#57534e">{mmss(lo)}</text>
      <text x={W - 10} y={H - 5} textAnchor="end" fontSize={10} fill="#57534e">{mmss(hi)}</text>
    </svg>
  );
}

function Trace({ trace, label }: { trace: number[]; label: string }) {
  const W = 400;
  const H = 140;
  const lo = Math.min(...trace);
  const hi = Math.max(...trace);
  const pts = trace.map((v, i) => `${10 + (i / Math.max(trace.length - 1, 1)) * (W - 20)},${H - 22 - ((v - lo) / Math.max(hi - lo, 1e-9)) * (H - 34)}`);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" className="w-full" aria-label={label}>
      <rect width={W} height={H} fill="#fff" />
      <polyline points={pts.join(" ")} fill="none" stroke="#0f766e" strokeWidth={1.5} />
      <text x={10} y={H - 5} fontSize={10} fill="#57534e">lap 1</text>
      <text x={W - 10} y={H - 5} textAnchor="end" fontSize={10} fill="#57534e">lap {trace.length}</text>
      <text x={12} y={12} fontSize={10} fill="#57534e">{hi.toFixed(1)} s</text>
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

  if (index.error) return <ErrorBox message={index.error} />;
  if (index.loading || !index.data) return <Loading what="race list" />;
  if (index.data.races.length === 0) return <Empty>No races have been exported yet.</Empty>;
  const p = params.data;
  const upd = (key: number, patch: Partial<StopRow>) => setStops((s) => s.map((r) => (r.key === key ? { ...r, ...patch } : r)));

  return (
    <div>
      <div className="flex flex-wrap gap-4">
        <div className="flex flex-col gap-1">
          <label htmlFor="srace">Race</label>
          <select id="srace" value={raceId ?? ""} onChange={(e) => setRaceId(e.target.value)}>
            {index.data.races.map((r) => (
              <option key={r.id} value={r.id}>{r.season} {r.event_name}</option>
            ))}
          </select>
        </div>
        {p && (
          <div className="flex flex-col gap-1">
            <label htmlFor="start">Starting tyre</label>
            <select id="start" value={start} onChange={(e) => setStart(Number(e.target.value))}>
              {p.compounds.map((c, i) => (<option key={c} value={i}>{c}</option>))}
            </select>
          </div>
        )}
      </div>
      {params.error && <div className="mt-4"><ErrorBox message={params.error} /></div>}
      {params.loading && <div className="mt-4"><Loading what="race parameters" /></div>}

      {p && (
        <>
          <h2>Your plan</h2>
          <p className="text-sm text-muted">Each stop is a pit at the start of a lap, for a new set of the chosen compound.</p>
          <ul className="mt-2 flex flex-col gap-2">
            {stops.map((s, i) => (
              <li key={s.key} className="flex flex-wrap items-end gap-3">
                <div className="flex flex-col gap-1">
                  <label htmlFor={`lap-${s.key}`}>Stop {i + 1} lap</label>
                  <input id={`lap-${s.key}`} type="number" min={2} max={p.total_laps} value={s.lap}
                    onChange={(e) => upd(s.key, { lap: Number(e.target.value) })} />
                </div>
                <div className="flex flex-col gap-1">
                  <label htmlFor={`cmp-${s.key}`}>Stop {i + 1} tyre</label>
                  <select id={`cmp-${s.key}`} value={s.compound} onChange={(e) => upd(s.key, { compound: Number(e.target.value) })}>
                    {p.compounds.map((c, k) => (<option key={c} value={k}>{c}</option>))}
                  </select>
                </div>
                <button type="button" onClick={() => setStops((all) => all.filter((r) => r.key !== s.key))}>
                  Remove stop {i + 1}
                </button>
              </li>
            ))}
          </ul>
          <div className="mt-3">
            <button type="button" disabled={stops.length >= 4}
              onClick={() => setStops((s) => [...s, { key: keySeq.current++, lap: Math.round(p.total_laps * 0.7), compound: 1 }])}>
              Add stop
            </button>
          </div>

          {err && <div className="mt-4"><ErrorBox message={err} /></div>}
          {!result && !err && <div className="mt-4"><Loading what="engine results" /></div>}
          {result && (
            <div aria-live="polite" aria-busy={busy}>
              {!result.valid && <p role="alert" className="mt-4 text-danger">{result.reason}</p>}
              <h2>Result</h2>
              <p className="text-sm text-muted">
                Model estimates from {N_SCENARIOS} simulated safety-car scenarios with a fixed seed. They are not measured outcomes.
              </p>
              <dl className="mt-2 grid gap-3 sm:grid-cols-3">
                <div className="rounded border border-line bg-panel p-3">
                  <dt className="text-sm text-muted">Probability your plan beats the optimal policy</dt>
                  <dd className="text-xl font-semibold">{(result.probUserFastest * 100).toFixed(1)} per cent</dd>
                </div>
                <div className="rounded border border-line bg-panel p-3">
                  <dt className="text-sm text-muted">Mean gap to optimal policy</dt>
                  <dd className="text-xl font-semibold">{result.gapToOptimalS.toFixed(1)} s</dd>
                </div>
                <div className="rounded border border-line bg-panel p-3">
                  <dt className="text-sm text-muted">Your finish time, 10th, 50th, 90th percentile</dt>
                  <dd className="text-lg font-semibold">
                    {mmss(result.userP10S)} / {mmss(result.userP50S)} / {mmss(result.userP90S)}
                  </dd>
                </div>
              </dl>
              <p className="mt-3">
                Optimal green-flag plan:{" "}
                {result.optimalPlan.length === 0
                  ? "no stop"
                  : result.optimalPlan.map((s, i) => (
                      <span key={i} style={{ color: colorOf(p.compounds[s.compound] ?? "") }} className="font-semibold">
                        {i > 0 ? ", " : ""}lap {s.lap} {p.compounds[s.compound]}
                      </span>
                    ))}
                . Value of reacting to a safety car: {result.scOptionValueS.toFixed(1)} s over the best fixed plan.
              </p>
              <div className="mt-4 grid gap-4 sm:grid-cols-2">
                <figure>
                  <figcaption className="text-sm font-semibold">Lap trace, green flag, your plan</figcaption>
                  <div className="rounded border border-line"><Trace trace={result.lapTrace} label="Lap time by lap for your plan under green flag" /></div>
                </figure>
                <figure>
                  <figcaption className="text-sm font-semibold">Finishing time: your plan (teal) against optimal policy (grey)</figcaption>
                  <div className="rounded border border-line">
                    <Histogram a={result.userTimesS} b={result.optimalTimesS} label="Histogram of simulated finishing times for your plan and the optimal policy" />
                  </div>
                </figure>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
