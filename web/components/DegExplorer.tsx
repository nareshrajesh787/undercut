"use client";
import { useMemo, useState } from "react";
import { ErrorBox, Loading } from "./States";
import { CompoundChip } from "./ui";
import { colorOf } from "../lib/compound";
import type { Deg } from "../lib/types";
import { useSiteJson } from "../lib/useJson";

const COMPOUNDS = ["SOFT", "MEDIUM", "HARD"];
const ERAS = ["2022-2025", "2026"];
type View = "both" | "2022-2025" | "2026";

/** Era spread per compound and the realized slope of every race at one circuit. */
export default function DegExplorer() {
  const deg = useSiteJson<Deg>("deg.json");
  const [view, setView] = useState<View>("both");
  const circuits = useMemo(() => {
    const m = new Map<number, string>();
    for (const r of deg.data?.by_race ?? []) m.set(r.circuit_key, r.circuit_name);
    return [...m.entries()].sort((a, b) => a[1].localeCompare(b[1]));
  }, [deg.data]);
  const [circuit, setCircuit] = useState<number | null>(null);
  if (deg.error) return <ErrorBox message={deg.error} />;
  if (!deg.data) return <Loading what="degradation data" />;
  const d = deg.data;
  const sel = circuit ?? circuits[0]?.[0] ?? null;
  const rows = d.by_race.filter((r) => r.circuit_key === sel);
  const all = d.by_era.flatMap((e) => [e.p10, e.p90]);
  const lo = Math.min(...all, ...d.by_race.map((r) => r.slope_s_per_lap));
  const hi = Math.max(...all, ...d.by_race.map((r) => r.slope_s_per_lap));
  const W = 560;
  const L = 78;
  const x = (v: number) => L + ((v - lo) / Math.max(hi - lo, 1e-9)) * (W - L - 16);
  const seasons = [...new Set(rows.map((r) => r.season))].sort();
  const eras = view === "both" ? ERAS : [view];
  const RH = 30;
  const H1 = 22 + COMPOUNDS.length * eras.length * RH + 28;
  const rowMax = Math.max(...rows.map((r) => Math.abs(r.slope_s_per_lap)), 1e-9);

  return (
    <div>
      <h2 className="!mt-0">Wear slope spread by era</h2>
      <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Era">
        {(["both", "2022-2025", "2026"] as View[]).map((v) => (
          <button key={v} type="button" className="tab" aria-pressed={view === v} onClick={() => setView(v)}>
            {v === "both" ? "Compare both" : v}
          </button>
        ))}
      </div>
      <p className="text-sm text-muted">Bars run from the 10th to the 90th percentile of realized slopes. The white tick is the median. A bar further right wears faster.</p>
      <div className="card mt-2 !p-1">
        <svg viewBox={`0 0 ${W} ${H1}`} role="img" className="w-full" aria-label="Wear slope spread by compound and era" key={view}>
          <rect width={W} height={H1} fill="#0B0F15" />
          {lo < 0 && hi > 0 && <line x1={x(0)} x2={x(0)} y1={8} y2={H1 - 24} stroke="#323A47" strokeDasharray="4 4" />}
          {COMPOUNDS.flatMap((c, ci) =>
            eras.map((era, ei) => {
              const e = d.by_era.find((r) => r.compound === c && r.era === era);
              const yy = 24 + (ci * eras.length + ei) * RH;
              if (!e) return null;
              const w = Math.max(x(e.p90) - x(e.p10), 3);
              return (
                <g key={c + era}>
                  <text x={6} y={yy + 4} fontSize={12} fill="#ECE8DF" fontWeight={700}>{c.slice(0, 1)} {era}</text>
                  <rect className="grow" x={x(e.p10)} y={yy - 7} width={w} height={14} rx={7} fill={colorOf(c)} opacity={era === "2026" ? 1 : 0.5} />
                  <rect x={x(e.p50) - 1.5} y={yy - 10} width={3} height={20} rx={1.5} fill="#ffffff" />
                </g>
              );
            }),
          )}
          <text x={L} y={H1 - 6} fontSize={11} fill="#A6A59D">{lo.toFixed(2)} s per lap</text>
          <text x={W - 10} y={H1 - 6} textAnchor="end" fontSize={11} fill="#A6A59D">{hi.toFixed(2)} s per lap</text>
        </svg>
      </div>

      <h2>Circuit explorer</h2>
      <div className="flex flex-col gap-1">
        <label htmlFor="circuit" className="text-sm font-semibold text-muted">Circuit</label>
        <select id="circuit" value={sel ?? ""} onChange={(e) => setCircuit(Number(e.target.value))} className="max-w-xs">
          {circuits.map(([k, name]) => (<option key={k} value={k}>{name}</option>))}
        </select>
      </div>
      {rows.length === 0 ? (
        <p className="mt-3 text-muted">No realized slopes at this circuit.</p>
      ) : (
        <div className="mt-3 grid gap-3 sm:grid-cols-3" key={sel}>
          {COMPOUNDS.map((c) => (
            <div key={c} className="card">
              <CompoundChip compound={c} />
              <ul className="!mt-3 flex flex-col gap-2">
                {seasons.map((s) => {
                  const r = rows.find((q) => q.season === s && q.compound === c);
                  return (
                    <li key={s} className="flex items-center gap-2 text-sm">
                      <span className="w-10 text-muted">{s}</span>
                      <span className="h-2.5 flex-1 rounded-full bg-raise" aria-hidden="true">
                        {r && <span className="grow block h-2.5 rounded-full" style={{ width: `${(Math.abs(r.slope_s_per_lap) / rowMax) * 100}%`, background: colorOf(c) }} />}
                      </span>
                      <span className="w-14 text-right tabular-nums">{r ? r.slope_s_per_lap : "n/a"}</span>
                    </li>
                  );
                })}
              </ul>
            </div>
          ))}
        </div>
      )}
      <div className="card mt-3 !p-0 overflow-x-auto" tabIndex={0} role="region" aria-label="Realized wear slopes by season at this circuit">
        <table>
          <caption className="sr-only">Realized wear slope in s per lap by season and compound</caption>
          <thead>
            <tr>
              <th scope="col">Season</th>
              {COMPOUNDS.map((c) => (<th scope="col" className="num" key={c}>{c}</th>))}
            </tr>
          </thead>
          <tbody>
            {seasons.map((s) => (
              <tr key={s}>
                <th scope="row">{s}</th>
                {COMPOUNDS.map((c) => {
                  const r = rows.find((q) => q.season === s && q.compound === c);
                  return <td className="num" key={c}>{r ? r.slope_s_per_lap : "n/a"}</td>;
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
