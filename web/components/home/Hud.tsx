"use client";
import { colorOf, nameOf } from "../../lib/compound";
import { pct } from "../../lib/scene";
import type { DegEra, LapModelRow, WearPoint } from "../../lib/types";

const TEAL = "#5ccfb4";
const AMBER = "#f2b91d";
const dim = (on: boolean): React.CSSProperties => ({ opacity: on ? 1 : 0.4, transition: "opacity 0.35s ease" });

/* ------------------------------------------------------------------ beat 2: tyres wear */

const AGE_LAPS = 30;
export function WearHud({ eras, step, scrolly }: { eras: DegEra[]; step: number; scrolly: boolean }) {
  const compounds = ["SOFT", "MEDIUM", "HARD"];
  const slope = (c: string, era: string) => eras.find((e) => e.compound === c && e.era === era)?.p50 ?? 0;
  const ymax = Math.max(...compounds.flatMap((c) => [slope(c, "2022-2025"), slope(c, "2026")])) * AGE_LAPS;
  const showNew = !scrolly || step >= 1;
  const line = (c: string, era: string) => `0,58 100,${58 - ((slope(c, era) * AGE_LAPS) / ymax) * 54}`;
  return (
    <div className="grid h-full gap-x-8 gap-y-3 lg:grid-cols-[1.1fr_1fr]">
      <figure className="flex min-h-0 flex-col">
        <figcaption className="label !mt-0">Lap time lost as a tyre ages, from new to {AGE_LAPS} laps old (median slope)</figcaption>
        <div className="relative mt-2 min-h-[8rem] flex-1">
          <svg viewBox="0 0 100 60" preserveAspectRatio="none" className="absolute inset-0 h-full w-full" role="img"
            aria-label="Lines showing the lap time lost as a tyre ages, one per compound. Each rises steadily; the steeper the line, the faster the compound wears.">
            <line x1="0" x2="100" y1="58" y2="58" stroke="#323A47" vectorEffect="non-scaling-stroke" />
            {compounds.map((c) => (
              <g key={c}>
                <polyline points={line(c, "2022-2025")} fill="none" stroke={colorOf(c)} strokeWidth="3" vectorEffect="non-scaling-stroke" strokeLinecap="round" />
                {showNew && (
                  <polyline points={line(c, "2026")} fill="none" stroke={colorOf(c)} strokeWidth="2" strokeDasharray="5 5" vectorEffect="non-scaling-stroke" opacity="0.9" />
                )}
              </g>
            ))}
          </svg>
          <span className="fine absolute bottom-0 left-0 translate-y-full">new</span>
          <span className="fine absolute bottom-0 right-0 translate-y-full">{AGE_LAPS} laps old</span>
        </div>
        <p className="fine !mt-6">Solid: 2022 to 2025. Dashed: 2026. Wear slope in seconds per lap.</p>
      </figure>
      <ul className="!mt-0 flex flex-col justify-center gap-3">
        {compounds.map((c) => (
          <li key={c} className="!max-w-none border-t border-line pt-2" style={dim(true)}>
            <div className="flex items-center gap-2">
              <span aria-hidden="true" className="inline-block h-3 w-8 rounded-sm" style={{ background: colorOf(c) }} />
              <span className="font-semibold">{nameOf(c)}</span>
            </div>
            <p className="!mt-1 text-sm">
              2022 to 2025: <span className="tnum font-semibold">{slope(c, "2022-2025")}</span> s per lap
              {showNew && (<>; 2026: <span className="tnum font-semibold">{slope(c, "2026")}</span> s per lap</>)}
            </p>
          </li>
        ))}
      </ul>
    </div>
  );
}

/* ------------------------------------------------------------------ beat 3: safety car */

export function ScHud({
  pit, slow, scEntry, vscEntry, step, scrolly,
}: { pit: number[]; slow: number[]; scEntry: number[]; vscEntry: number[]; step: number; scrolly: boolean }) {
  const states = [
    { name: "Green flag", slow: 0, extra: pit[0]!, on: step === 0 },
    { name: "Safety car", slow: slow[1]!, extra: pit[1]!, on: step === 1 },
    { name: "Virtual safety car", slow: slow[2]!, extra: pit[2]!, on: step === 1 },
  ];
  const max = Math.max(...states.map((s) => s.slow + s.extra));
  const top = Math.max(...scEntry, ...vscEntry);
  const sd = (on: boolean) => (scrolly ? dim(on) : undefined);
  return (
    <div className="grid h-full gap-x-8 gap-y-4 lg:grid-cols-[1.15fr_1fr]">
      <div className="flex flex-col justify-center" style={sd(step <= 1)}>
        <p className="label !mt-0">What a pit stop costs in each track state, in seconds (model, this race)</p>
        <ul className="!mt-2 flex flex-col gap-3">
          {states.map((s) => (
            <li key={s.name} className="!max-w-none" style={sd(s.on)}>
              <div className="flex justify-between gap-3 text-sm font-semibold"><span>{s.name}</span></div>
              <div className="mt-1 flex h-4 gap-0.5" aria-hidden="true">
                {s.slow > 0 && <span className="block h-full rounded-sm" style={{ width: `${pct(s.slow, max)}%`, background: "#566070" }} />}
                <span className="block h-full rounded-sm" style={{ width: `${pct(s.extra, max)}%`, background: s.slow > 0 ? AMBER : TEAL }} />
              </div>
              <p className="fine !mt-1">
                {s.slow > 0 && <>Every car loses <span className="tnum">{s.slow}</span> s a lap. </>}
                A stop adds <span className="tnum">{s.extra}</span> s.
              </p>
            </li>
          ))}
        </ul>
      </div>
      <figure className="flex min-h-0 flex-col" style={sd(step >= 2)}>
        <figcaption className="label !mt-0">Chance a safety car starts on each lap, from earlier races</figcaption>
        <div className="relative mt-2 min-h-[6rem] flex-1">
          <svg viewBox={`0 0 ${scEntry.length} 100`} preserveAspectRatio="none" className="absolute inset-0 h-full w-full" role="img"
            aria-label="Bars for the chance of a safety car on each lap. The first lap is highest, then the chance stays low and flat.">
            {scEntry.map((v, i) => (
              <rect key={i} x={i + 0.1} width={0.8} y={100 - (v / top) * 96} height={(v / top) * 96} fill={AMBER} />
            ))}
            {vscEntry.map((v, i) => (
              <rect key={i} x={i + 0.1} width={0.8} y={100 - (v / top) * 96 - 1.5} height={1.5} fill="#ece8df" opacity="0.9" />
            ))}
          </svg>
        </div>
        <p className="fine !mt-1">Lap 1: <span className="tnum">{scEntry[0]!.toFixed(3)}</span>. Later laps: about <span className="tnum">{scEntry[scEntry.length - 1]!.toFixed(4)}</span> each. White caps mark the virtual safety car.</p>
      </figure>
    </div>
  );
}

/* ------------------------------------------------------------------ beat 4: the model learns */

export function BeliefHud({
  wear, lap, setLap, scrolly,
}: { wear: WearPoint[]; lap: number; setLap: (l: number) => void; scrolly: boolean }) {
  const compounds = ["SOFT", "MEDIUM", "HARD"];
  const all = wear.flatMap((w) => compounds.flatMap((c) => [w.beta[c]![0] - w.beta[c]![1], w.beta[c]![0] + w.beta[c]![1]]));
  const lo = Math.min(...all);
  const hi = Math.max(...all);
  const x = (v: number) => pct(v - lo, hi - lo);
  const first = wear[0]!;
  const now = wear.find((w) => w.lap === lap) ?? wear[wear.length - 1]!;
  return (
    <div className="grid h-full gap-x-8 gap-y-3 lg:grid-cols-[1.4fr_1fr]">
      <div className="flex flex-col justify-center">
        <p className="label !mt-0">What the model believes about wear, in seconds per lap (mean and one standard deviation either side)</p>
        <ul className="!mt-3 flex flex-col gap-3">
          {compounds.map((c) => {
            const [m, sd] = now.beta[c]!;
            const [m0, sd0] = first.beta[c]!;
            return (
              <li key={c} className="!max-w-none">
                <div className="flex items-center gap-2 text-sm font-semibold">
                  <span aria-hidden="true" className="inline-block h-2.5 w-5 rounded-sm" style={{ background: colorOf(c) }} />
                  {nameOf(c)}
                  <span className="ml-auto font-normal tnum">{m} ± {sd}</span>
                </div>
                <div className="relative mt-1 h-4 rounded-sm bg-raise" aria-hidden="true">
                  <span className="absolute inset-y-0 rounded-sm border border-dashed" style={{ left: `${x(m0 - sd0)}%`, width: `${x(m0 + sd0) - x(m0 - sd0)}%`, borderColor: colorOf(c), opacity: 0.55 }} />
                  <span className="absolute inset-y-[3px] rounded-sm" style={{ left: `${x(m - sd)}%`, width: `${x(m + sd) - x(m - sd)}%`, background: colorOf(c), transition: scrolly ? "none" : "all 0.25s" }} />
                  <span className="absolute inset-y-0 w-0.5 bg-ink" style={{ left: `${x(m)}%` }} />
                </div>
              </li>
            );
          })}
        </ul>
        <p className="fine !mt-2">Dashed outline: the belief after lap {first.lap}. Solid: the belief now.</p>
      </div>
      <div className="flex flex-col justify-center gap-2">
        <label htmlFor="belief-lap" className="font-semibold">
          After lap <output htmlFor="belief-lap" className="tnum">{lap}</output> of the race
        </label>
        <input id="belief-lap" type="range" min={first.lap} max={wear[wear.length - 1]!.lap} step={1} value={lap} onChange={(e) => setLap(Number(e.target.value))} />
        <p className="fine !mt-0">{scrolly ? "Scroll, or drag, to run the race lap by lap." : "Drag to run the race lap by lap."} Each lap adds clean laps to the fit. The model updates in closed form.</p>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ beat 5: does it work */

const MODEL_COLOR: Record<string, string> = { M0: "#566070", M0b: "#8d98aa", M1: TEAL };
export function ScoreHud({
  rows, cutoff, setCutoff,
}: { rows: LapModelRow[]; cutoff: number; setCutoff: (c: number) => void }) {
  const cuts: [number, string][] = [[0.25, "A quarter"], [0.5, "Half"], [0.75, "Three quarters"]];
  const at = rows.filter((r) => r.cutoff === cutoff);
  const panels: { title: string; unit: string; val: (r: LapModelRow) => number | null; maxOf?: number }[] = [
    { title: "Remaining-time error", unit: "s", val: (r) => r.median_remaining_time_medae_s },
    { title: "Lap-time error", unit: "s", val: (r) => r.median_lap_rmse_s },
    { title: "Share of laps inside the 80% interval", unit: "", val: (r) => r.pooled_coverage_80, maxOf: 1 },
  ];
  return (
    <div className="flex h-full flex-col">
      <div role="group" aria-label="Forecast cutoff" className="flex flex-wrap items-center gap-2">
        <span className="label">Model has seen</span>
        {cuts.map(([c, name]) => (
          <button key={c} type="button" className="tab !min-h-9" aria-pressed={cutoff === c} onClick={() => setCutoff(c)}>{name} of the race</button>
        ))}
      </div>
      <div className="mt-3 grid flex-1 gap-x-8 gap-y-4 md:grid-cols-3">
        {panels.map((p) => {
          const max = p.maxOf ?? Math.max(...at.map((r) => p.val(r) ?? 0));
          return (
            <div key={p.title}>
              <p className="label !mt-0 font-semibold text-ink">{p.title}</p>
              <ul className="!mt-2 flex flex-col gap-2">
                {at.map((r) => {
                  const v = p.val(r);
                  return (
                    <li key={r.model} className="!max-w-none">
                      <div className="flex justify-between text-sm"><span className={r.model === "M1" ? "font-bold" : ""}>{r.model}</span><span className="tnum">{v === null ? "no interval" : `${v}${p.unit ? " s" : ""}`}</span></div>
                      <div className="hbar mt-0.5" aria-hidden="true">
                        {v !== null && <span style={{ width: `${pct(v, max)}%`, background: MODEL_COLOR[r.model] ?? "#8d98aa" }} />}
                      </div>
                    </li>
                  );
                })}
              </ul>
              {p.maxOf && <p className="fine !mt-1">A well-calibrated 80% interval covers 0.8.</p>}
            </div>
          );
        })}
      </div>
    </div>
  );
}
