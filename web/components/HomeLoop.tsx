"use client";
import { useEffect, useState } from "react";
import { WearChart } from "./charts";
import { ErrorBox, Loading } from "./States";
import { CompoundChip } from "./ui";
import { colorOf } from "../lib/compound";
import { prefersReducedMotion } from "../lib/motion";
import type { RaceData } from "../lib/types";
import { useSiteJson } from "../lib/useJson";

const COMPOUNDS = ["SOFT", "MEDIUM", "HARD"];

/** Short loop of the replay: the wear belief for one compound narrowing lap by lap. */
export default function HomeLoop() {
  const race = useSiteJson<RaceData>("races/2026-21.json");
  const [lap, setLap] = useState(1);
  const [playing, setPlaying] = useState(false);
  const [compound, setCompound] = useState("MEDIUM");
  const n = race.data?.wear.length ?? 0;

  useEffect(() => {
    if (!prefersReducedMotion()) setPlaying(true);
  }, []);
  useEffect(() => {
    if (!playing || n === 0) return;
    const t = setInterval(() => setLap((l) => (l >= n ? 1 : l + 1)), 350);
    return () => clearInterval(t);
  }, [playing, n]);

  if (race.error) return <ErrorBox message={race.error} />;
  if (!race.data) return <Loading what="replay preview" />;
  return (
    <div className="card kerb-top pt-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="font-bold">
          {race.data.season} {race.data.event_name}: wear belief, lap <span className="text-accent tabular-nums">{lap}</span>
        </p>
        <div role="group" aria-label="Compound" className="flex flex-wrap gap-2">
          {COMPOUNDS.map((c) => (
            <button
              key={c}
              type="button"
              aria-pressed={compound === c}
              onClick={() => setCompound(c)}
              className="!min-h-9 !px-2 !py-0.5"
              style={compound === c ? { borderColor: colorOf(c), boxShadow: `0 0 0 1px ${colorOf(c)}` } : undefined}
            >
              <CompoundChip compound={c} />
            </button>
          ))}
        </div>
      </div>
      <div className="mx-auto mt-3 max-w-2xl overflow-hidden rounded-lg border border-line">
        <WearChart wear={race.data.wear} compound={compound} lap={lap} />
      </div>
      <div className="mt-3 flex items-center gap-3">
        <button type="button" className="primary" onClick={() => setPlaying((p) => !p)} aria-pressed={playing}>
          {playing ? "Pause" : "Play"} loop
        </button>
        <p className="!mt-0 text-sm text-muted">The band narrows as clean laps arrive.</p>
      </div>
    </div>
  );
}
