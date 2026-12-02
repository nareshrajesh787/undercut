"use client";
import { useEffect, useMemo, useState } from "react";
import { StintChart, WearChart } from "./charts";
import { Empty, ErrorBox, Loading } from "./States";
import { TrackMap, type TrackCar } from "./Track";
import { CompoundChip, Legend } from "./ui";
import { colorOf, INK_ON_FILL, letterOf } from "../lib/compound";
import type { RaceData, RaceIndexEntry } from "../lib/types";
import { useSiteJson } from "../lib/useJson";

const COMPOUNDS = ["SOFT", "MEDIUM", "HARD"];

function Action({ a }: { a: string }) {
  return a === "stay" ? <span className="font-bold">stay out</span> : (
    <span className="inline-flex items-center gap-2 align-middle">
      <span className="font-bold">pit for</span> <CompoundChip compound={a} />
    </span>
  );
}

export default function ReplayView() {
  const index = useSiteJson<{ races: RaceIndexEntry[] }>("races/index.json");
  const [raceId, setRaceId] = useState<string | null>(null);
  const [driverCode, setDriverCode] = useState<string | null>(null);
  const [lap, setLap] = useState(1);
  const [playing, setPlaying] = useState(false);

  useEffect(() => {
    if (index.data && raceId === null) {
      const races = index.data.races;
      setRaceId((races.find((r) => r.id === "2026-21") ?? races[0])?.id ?? null);
    }
  }, [index.data, raceId]);

  const race = useSiteJson<RaceData>(raceId ? `races/${raceId}.json` : null);
  const data = race.data;
  const maxLap = data?.wear.length ?? 1;

  useEffect(() => {
    if (!data) return;
    setDriverCode((cur) =>
      cur && data.drivers.some((d) => d.driver === cur)
        ? cur
        : (data.drivers.find((d) => d.advice.length > 0) ?? data.drivers[0])?.driver ?? null,
    );
    setLap((l) => Math.min(Math.max(l, 1), data.wear.length));
    setPlaying(false);
  }, [data]);

  useEffect(() => {
    if (!playing) return;
    const t = setInterval(() => {
      setLap((l) => {
        if (l >= maxLap) {
          setPlaying(false);
          return l;
        }
        return l + 1;
      });
    }, 1500);
    return () => clearInterval(t);
  }, [playing, maxLap]);

  const driver = useMemo(() => data?.drivers.find((d) => d.driver === driverCode) ?? null, [data, driverCode]);

  const cars = useMemo<TrackCar[]>(() => {
    if (!data) return [];
    return data.drivers.map((d, i) => {
      const s = d.stints.find((x) => x.start_lap <= lap && lap <= x.end_lap);
      const pit = d.stints.some((x, k) => x.end_lap === lap && k < d.stints.length - 1);
      return {
        key: d.driver,
        code: d.driver,
        order: i,
        color: s ? colorOf(s.compound) : "#4a5588",
        pit,
        selected: d.driver === driverCode,
        compound: s?.compound ?? "none",
      };
    });
  }, [data, lap, driverCode]);

  if (index.error) return <ErrorBox message={index.error} />;
  if (index.loading || !index.data) return <Loading what="race list" />;
  if (index.data.races.length === 0) return <Empty>No races have been exported yet.</Empty>;

  const advice = driver?.advice.find((a) => a.lap === lap) ?? null;
  const stint = driver?.stints.find((s) => s.start_lap <= lap && lap <= s.end_lap) ?? null;
  const neut = data?.neutralizations.find((n) => n.start_lap <= lap + 1 && lap + 1 <= n.end_lap) ?? null;
  const wearNow = data?.wear.find((w) => w.lap === lap) ?? null;
  const pitting = cars.filter((c) => c.pit);

  return (
    <div>
      <div className="card flex flex-wrap items-end gap-4">
        <div className="flex flex-col gap-1">
          <label htmlFor="race" className="text-sm font-semibold text-muted">Race</label>
          <select id="race" value={raceId ?? ""} onChange={(e) => setRaceId(e.target.value)}>
            {index.data.races.map((r) => (
              <option key={r.id} value={r.id}>
                {r.season} {r.event_name}
              </option>
            ))}
          </select>
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor="driver" className="text-sm font-semibold text-muted">Driver</label>
          <select id="driver" value={driverCode ?? ""} onChange={(e) => setDriverCode(e.target.value)} disabled={!data}>
            {(data?.drivers ?? []).map((d) => (
              <option key={d.driver} value={d.driver}>
                {d.driver}
              </option>
            ))}
          </select>
        </div>
        <Legend />
      </div>

      {race.error && <div className="mt-4"><ErrorBox message={race.error} /></div>}
      {race.loading && <div className="mt-4"><Loading what="race" /></div>}

      {data && driver && (
        <>
          <p className="mt-4 text-muted">
            {data.season} {data.event_name}, {data.circuit_name}. {data.total_laps} laps.
          </p>
          <div className="card kerb-top mt-3 pt-6">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <label htmlFor="lap" className="font-semibold">
                Lap <output htmlFor="lap" className="stat-num text-3xl text-accent">{lap}</output> of {data.total_laps}
              </label>
              <div className="flex gap-2">
                <button type="button" onClick={() => setLap((l) => Math.max(1, l - 1))} disabled={lap <= 1} aria-label="Previous lap">&larr;</button>
                <button type="button" className="primary" onClick={() => { if (lap >= maxLap) setLap(1); setPlaying((p) => !p); }} aria-pressed={playing}>
                  {playing ? "Pause" : "Play"}
                </button>
                <button type="button" onClick={() => setLap((l) => Math.min(maxLap, l + 1))} disabled={lap >= maxLap} aria-label="Next lap">&rarr;</button>
              </div>
            </div>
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
              onChange={(e) => { setPlaying(false); setLap(Number(e.target.value)); }}
              className="mt-2"
            />
            <p className="text-sm text-muted">Arrow keys step one lap. Advice is given at the end of the selected lap.</p>
          </div>

          <div className="mt-4 grid gap-4 lg:grid-cols-[1.35fr_1fr]">
            <figure className="card !p-2">
              <TrackMap cars={cars} lap={lap} />
              <figcaption className="px-2 pb-1 pt-2 text-sm text-muted">
                Each step drives every car round a stylised loop. Tyre colour and pit-lane stops come from the exported stints.
                Spacing between cars is illustrative and is not a gap or a race position.
                {neut && <span className="ml-1 font-bold text-medium">{neut.type} out around this lap.</span>}
                {pitting.length > 0 && <span className="ml-1">In the pit lane: {pitting.map((c) => c.code).join(", ")}.</span>}
              </figcaption>
            </figure>

            <div>
              <h2 className="!mt-0">Advice for {driver.driver}</h2>
              {advice ? (
                <div className="card kerb-top pt-6" aria-live="polite" key={`${driver.driver}-${lap}`}>
                  <p className="!mt-0">
                    <span className="eyebrow block">Green flag</span>
                    <Action a={advice.green} />
                  </p>
                  <p>
                    <span className="eyebrow block !text-hot">If the safety car comes out</span>
                    <Action a={advice.sc} />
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
            </div>
          </div>

          <h2>Tyre board</h2>
          <p className="text-sm text-muted">Compound on each car at this lap. Choose a driver to follow.</p>
          <ul className="!mt-3 grid grid-cols-3 gap-2 sm:grid-cols-6 lg:grid-cols-11">
            {cars.map((c) => (
              <li key={c.key}>
                <button
                  type="button"
                  aria-pressed={c.selected}
                  onClick={() => setDriverCode(c.key)}
                  className="flex w-full items-center justify-between gap-1 !px-2 text-sm"
                  style={c.selected ? { borderColor: "#b8f23a", boxShadow: "0 0 0 1px #b8f23a" } : undefined}
                >
                  <span>{c.code}</span>
                  <span className="chip-dot !h-5 !w-5 !text-[0.65rem]" style={{ background: c.color, color: INK_ON_FILL }}>
                    {c.compound === "none" ? "-" : letterOf(c.compound)}
                  </span>
                  {c.pit && <span className="sr-only">in the pit lane</span>}
                </button>
              </li>
            ))}
          </ul>

          <h2>Stints and advice for {driver.driver}</h2>
          <div className="mx-auto max-w-3xl overflow-hidden rounded-xl border border-line">
            <StintChart driver={driver} neutralizations={data.neutralizations} totalLaps={data.total_laps} lap={lap} />
          </div>
          <p className="text-sm text-muted">
            Stints are what the driver ran. Pit window shades the laps where the green-flag policy says pit,
            coloured by the compound it picks. SC reaction marks laps where it would pit under a safety car.
            The vertical line is the selected lap. Lighter bands are SC or VSC periods.
          </p>

          <h2>Wear belief narrowing</h2>
          <p className="text-sm text-muted">
            Wear slope in s per lap, mean with a band of one standard deviation, fitted only on laps up to the selected lap.
            Brighter area is what is known so far.
          </p>
          <div className="mt-2 grid gap-4 sm:grid-cols-3">
            {COMPOUNDS.map((c) => (
              <figure key={c} className="card lift !p-0">
                <figcaption className="px-3 pt-2"><CompoundChip compound={c} /></figcaption>
                <WearChart wear={data.wear} compound={c} lap={lap} />
              </figure>
            ))}
          </div>
          <details className="mt-4">
            <summary className="cursor-pointer font-semibold">Stints as a table</summary>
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
