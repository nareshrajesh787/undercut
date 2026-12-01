"use client";
import { useMemo, useState } from "react";
import { ErrorBox, Loading } from "./States";
import { colorOf } from "../lib/compound";
import type { Deg } from "../lib/types";
import { useSiteJson } from "../lib/useJson";

const COMPOUNDS = ["SOFT", "MEDIUM", "HARD"];

/** Era spread per compound and the realized slope of every race at one circuit. */
export default function DegExplorer() {
  const deg = useSiteJson<Deg>("deg.json");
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
  const W = 400;
  const x = (v: number) => 60 + ((v - lo) / Math.max(hi - lo, 1e-9)) * (W - 70);
  const seasons = [...new Set(rows.map((r) => r.season))].sort();
  const eras = ["2022-2025", "2026"];
  const H1 = 24 + COMPOUNDS.length * eras.length * 22 + 20;
  return (
    <div>
      <h2>Wear slope spread by era (chart)</h2>
      <p className="text-sm text-muted">Bars run from the 10th to the 90th percentile of realized slopes. The dot is the median.</p>
      <div className="mt-2 rounded border border-line">
        <svg viewBox={`0 0 ${W} ${H1}`} role="img" className="w-full" aria-label="Wear slope spread by compound and era">
          <rect width={W} height={H1} fill="#fff" />
          {COMPOUNDS.flatMap((c, ci) =>
            eras.map((era, ei) => {
              const e = d.by_era.find((r) => r.compound === c && r.era === era);
              const yy = 18 + (ci * eras.length + ei) * 22;
              if (!e) return null;
              return (
                <g key={c + era}>
                  <text x={4} y={yy + 4} fontSize={10} fill="#1c1917">{c.slice(0, 1)} {era}</text>
                  <line x1={x(e.p10)} x2={x(e.p90)} y1={yy} y2={yy} stroke={colorOf(c)} strokeWidth={era === "2026" ? 3 : 6} strokeLinecap="round" opacity={era === "2026" ? 1 : 0.45} />
                  <circle cx={x(e.p50)} cy={yy} r={4} fill="#fff" stroke={colorOf(c)} strokeWidth={2} />
                </g>
              );
            }),
          )}
          <text x={60} y={H1 - 4} fontSize={10} fill="#57534e">{lo.toFixed(2)} s per lap</text>
          <text x={W - 10} y={H1 - 4} textAnchor="end" fontSize={10} fill="#57534e">{hi.toFixed(2)} s per lap</text>
        </svg>
      </div>

      <h2>Circuit explorer</h2>
      <div className="flex flex-col gap-1">
        <label htmlFor="circuit">Circuit</label>
        <select id="circuit" value={sel ?? ""} onChange={(e) => setCircuit(Number(e.target.value))}>
          {circuits.map(([k, name]) => (<option key={k} value={k}>{name}</option>))}
        </select>
      </div>
      <div className="mt-3 overflow-x-auto" tabIndex={0} role="region" aria-label="Realized wear slopes by season at this circuit">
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
