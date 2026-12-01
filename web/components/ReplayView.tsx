"use client";
import { useEffect, useMemo, useState } from "react";
import { StintChart, WearChart } from "./charts";
import { Empty, ErrorBox, Loading } from "./States";
import { colorOf } from "../lib/compound";
import type { RaceData, RaceIndexEntry } from "../lib/types";
import { useSiteJson } from "../lib/useJson";

const COMPOUNDS = ["SOFT", "MEDIUM", "HARD"];

function actionText(a: string): string {
  return a === "stay" ? "stay out" : `pit for ${a}`;
}

export default function ReplayView() {
  const index = useSiteJson<{ races: RaceIndexEntry[] }>("races/index.json");
  const [raceId, setRaceId] = useState<string | null>(null);
  const [driverCode, setDriverCode] = useState<string | null>(null);
  const [lap, setLap] = useState(1);

  useEffect(() => {
    if (index.data && raceId === null) {
      const races = index.data.races;
      setRaceId((races.find((r) => r.id === "2026-21") ?? races[0])?.id ?? null);
    }
  }, [index.data, raceId]);

  const race = useSiteJson<RaceData>(raceId ? `races/${raceId}.json` : null);
  const data = race.data;

  useEffect(() => {
    if (!data) return;
    setDriverCode((cur) =>
      cur && data.drivers.some((d) => d.driver === cur)
        ? cur
        : (data.drivers.find((d) => d.advice.length > 0) ?? data.drivers[0])?.driver ?? null,
    );
    setLap((l) => Math.min(Math.max(l, 1), data.wear.length));
  }, [data]);

  const driver = useMemo(() => data?.drivers.find((d) => d.driver === driverCode) ?? null, [data, driverCode]);

  if (index.error) return <ErrorBox message={index.error} />;
  if (index.loading || !index.data) return <Loading what="race list" />;
  if (index.data.races.length === 0) return <Empty>No races have been exported yet.</Empty>;

  const maxLap = data?.wear.length ?? 1;
  const advice = driver?.advice.find((a) => a.lap === lap) ?? null;
  const stint = driver?.stints.find((s) => s.start_lap <= lap && lap <= s.end_lap) ?? null;
  const neut = data?.neutralizations.find((n) => n.start_lap <= lap + 1 && lap + 1 <= n.end_lap) ?? null;
  const wearNow = data?.wear.find((w) => w.lap === lap) ?? null;

  return (
    <div>
      <div className="flex flex-wrap gap-4">
        <div className="flex flex-col gap-1">
          <label htmlFor="race">Race</label>
          <select id="race" value={raceId ?? ""} onChange={(e) => setRaceId(e.target.value)}>
            {index.data.races.map((r) => (
              <option key={r.id} value={r.id}>
                {r.season} {r.event_name}
              </option>
            ))}
          </select>
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor="driver">Driver</label>
          <select id="driver" value={driverCode ?? ""} onChange={(e) => setDriverCode(e.target.value)} disabled={!data}>
            {(data?.drivers ?? []).map((d) => (
              <option key={d.driver} value={d.driver}>
                {d.driver}
              </option>
            ))}
          </select>
        </div>
      </div>

      {race.error && <div className="mt-4"><ErrorBox message={race.error} /></div>}
      {race.loading && <div className="mt-4"><Loading what="race" /></div>}

      {data && driver && (
        <>
          <p className="mt-4 text-muted">
            {data.season} {data.event_name}, {data.circuit_name}. {data.total_laps} laps.
          </p>
          <div className="mt-4 rounded border border-line bg-panel p-4">
            <label htmlFor="lap" className="font-semibold">
              Lap <output htmlFor="lap">{lap}</output> of {data.total_laps}
            </label>
            <input
              id="lap"
              type="range"
              min={1}
              max={maxLap}
              step={1}
              value={lap}
              aria-valuemin={1}
              aria-valuemax={maxLap}
              aria-valuenow={lap}
              aria-valuetext={`Lap ${lap} of ${data.total_laps}`}
              onChange={(e) => setLap(Number(e.target.value))}
            />
            <p className="text-sm text-muted">Arrow keys step one lap. Advice is given at the end of the selected lap.</p>
          </div>

          <h2>Stints and advice for {driver.driver}</h2>
          <div className="rounded border border-line">
            <StintChart driver={driver} neutralizations={data.neutralizations} totalLaps={data.total_laps} lap={lap} />
          </div>
          <p className="text-sm text-muted">
            Stints are what the driver ran. Pit window shades the laps where the green-flag policy says pit,
            coloured by the compound it picks. SC reaction marks laps where it would pit under a safety car.
            The vertical line is the selected lap. Grey bands are SC or VSC periods.
          </p>

          <h2>Advice at this lap</h2>
          {advice ? (
            <div className="rounded border border-line bg-panel p-4" aria-live="polite">
              <p>
                <strong>Green flag:</strong> {actionText(advice.green)}.
              </p>
              <p>
                <strong>If the safety car comes out:</strong> {actionText(advice.sc)}.
              </p>
              <h3>Why</h3>
              <ul className="bullets">
                {stint && <li>Running on {stint.compound} (laps {stint.start_lap} to {stint.end_lap} of this stint).</li>}
                {wearNow && stint && wearNow.beta[stint.compound] && (
                  <li>
                    Wear belief for {stint.compound} after this lap: {wearNow.beta[stint.compound]![0]} plus or minus{" "}
                    {wearNow.beta[stint.compound]![1]} s per lap.
                  </li>
                )}
                {neut && <li>A {neut.type} is out around this lap (laps {neut.start_lap} to {neut.end_lap}).</li>}
                <li>The policy comes from the closed-loop DP and is refreshed every few laps.</li>
              </ul>
            </div>
          ) : (
            <Empty>No advice at this lap: the driver is not running or the tyre is not known.</Empty>
          )}

          <h2>Wear belief narrowing</h2>
          <p className="text-sm text-muted">
            Wear slope in s per lap, mean with a band of one standard deviation, fitted only on laps up to the selected lap.
            Darker area is what is known so far.
          </p>
          <div className="mt-2 grid gap-4 sm:grid-cols-3">
            {COMPOUNDS.map((c) => (
              <figure key={c} className="rounded border border-line">
                <figcaption className="px-2 pt-1 text-sm font-semibold" style={{ color: colorOf(c) }}>
                  {c}
                </figcaption>
                <WearChart wear={data.wear} compound={c} lap={lap} />
              </figure>
            ))}
          </div>
          <details className="mt-4">
            <summary className="cursor-pointer">Stints as a table</summary>
            <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Stints table">
              <table>
                <caption className="sr-only">Stints for {driver.driver}</caption>
                <thead>
                  <tr><th scope="col">Compound</th><th scope="col" className="num">From lap</th><th scope="col" className="num">To lap</th></tr>
                </thead>
                <tbody>
                  {driver.stints.map((s, i) => (
                    <tr key={i}><td>{s.compound}</td><td className="num">{s.start_lap}</td><td className="num">{s.end_lap}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        </>
      )}
    </div>
  );
}
