"use client";
import { useMemo, useState } from "react";
import { ErrorBox, Loading } from "./States";
import { CompoundChip } from "./ui";
import { colorOf, nameOf } from "../lib/compound";
import { pct } from "../lib/scene";
import type { Deg } from "../lib/types";
import { useSiteJson } from "../lib/useJson";

const COMPOUNDS = ["SOFT", "MEDIUM", "HARD"];
const ERAS = ["2022-2025", "2026"];
type View = "both" | "2022-2025" | "2026";
const OUTLINE = "inset 0 0 0 1px rgba(16,20,27,0.4)";

/** Era spread per compound as stint-style bars (10th to 90th percentile, tick at the median), and the realized slope at one circuit. */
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
  const lo = Math.min(...d.by_era.map((e) => e.p10));
  const hi = Math.max(...d.by_era.map((e) => e.p90));
  const at = (v: number) => pct(v - lo, hi - lo);
  const seasons = [...new Set(rows.map((r) => r.season))].sort();
  const eras = view === "both" ? ERAS : [view];
  const rowMax = Math.max(...d.by_race.map((r) => Math.abs(r.slope_s_per_lap)), 1e-9);

  return (
    <div>
      <h2 className="!mt-0">How fast each compound wears</h2>
      <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Era">
        {(["both", "2022-2025", "2026"] as View[]).map((v) => (
          <button key={v} type="button" className="tab" aria-pressed={view === v} onClick={() => setView(v)}>
            {v === "both" ? "Compare both" : v}
          </button>
        ))}
      </div>
      <p className="fine mt-3 max-w-[62ch]">
        Each bar runs from the 10th to the 90th percentile of realized wear slopes (seconds lost per lap, per race). The dark tick is the median.
        A bar further right wears faster. A slope can dip below zero when a car gets faster as fuel burns off.
      </p>

      <div className="mt-4 flex flex-col gap-5">
        {COMPOUNDS.map((c) => (
          <div key={c} className="grid items-start gap-x-6 gap-y-1 md:grid-cols-[8rem_1fr]">
            <div className="pt-0.5"><CompoundChip compound={c} /></div>
            <div className="flex flex-col gap-2">
              {eras.map((era) => {
                const e = d.by_era.find((r) => r.compound === c && r.era === era);
                if (!e) return null;
                return (
                  <div key={era}>
                    <div className="relative h-5 rounded-sm bg-raise" role="img" aria-label={`${nameOf(c)}, ${era}: 10th percentile ${e.p10}, median ${e.p50}, 90th percentile ${e.p90} seconds per lap`}>
                      <span className="grow absolute inset-y-0.5 rounded-sm" style={{ left: `${at(e.p10)}%`, width: `${Math.max(at(e.p90) - at(e.p10), 0.8)}%`, background: colorOf(c), boxShadow: OUTLINE, opacity: era === "2026" ? 1 : 0.7 }} />
                      <span className="absolute -inset-y-0.5 w-[3px] rounded-sm bg-[#10141b]" style={{ left: `${at(e.p50)}%` }} />
                    </div>
                    <p className="fine !mt-0.5">
                      <span className="font-semibold text-ink">{era}</span>: median <span className="tnum">{e.p50}</span>, range <span className="tnum">{e.p10}</span> to <span className="tnum">{e.p90}</span> s per lap, <span className="tnum">{e.n_races}</span> race{e.n_races === 1 ? "" : "s"}
                    </p>
                  </div>
                );
              })}
            </div>
          </div>
        ))}
        <p className="fine !mt-0 flex justify-between md:pl-[9.5rem]" aria-hidden="true">
          <span>{lo} s per lap</span>
          <span>{hi} s per lap</span>
        </p>
      </div>

      <h2>One circuit, season by season</h2>
      <div className="flex flex-col gap-1">
        <label htmlFor="circuit" className="text-sm font-semibold text-muted">Circuit</label>
        <select id="circuit" value={sel ?? ""} onChange={(e) => setCircuit(Number(e.target.value))} className="max-w-xs">
          {circuits.map(([k, name]) => (<option key={k} value={k}>{name}</option>))}
        </select>
      </div>
      {rows.length === 0 ? (
        <p className="mt-3 text-muted">No realized slopes at this circuit.</p>
      ) : (
        <div className="tbl-wrap mt-3" tabIndex={0} role="region" aria-label="Realized wear slopes by season at this circuit" key={sel}>
          <table className="stack">
            <caption className="sr-only">Realized wear slope in s per lap by season and compound. Bars are scaled to the largest slope at any circuit.</caption>
            <thead>
              <tr>
                <th scope="col">Season</th>
                {COMPOUNDS.map((c) => (<th scope="col" key={c}>{nameOf(c)}</th>))}
              </tr>
            </thead>
            <tbody>
              {seasons.map((s) => (
                <tr key={s}>
                  <th scope="row">{s}</th>
                  {COMPOUNDS.map((c) => {
                    const r = rows.find((q) => q.season === s && q.compound === c);
                    return (
                      <td key={c} data-label={nameOf(c)}>
                        {r ? (
                          <span className="flex min-w-[55%] flex-col gap-1 sm:min-w-0">
                            <span className="tnum">{r.slope_s_per_lap} s per lap</span>
                            <span className="hbar !h-2" aria-hidden="true">
                              <span className="grow" style={{ width: `${pct(Math.abs(r.slope_s_per_lap), rowMax)}%`, background: colorOf(c), boxShadow: OUTLINE }} />
                            </span>
                          </span>
                        ) : "n/a"}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
