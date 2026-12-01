"use client";
import { useEffect, useState } from "react";
import { WearChart } from "./charts";
import { ErrorBox, Loading } from "./States";
import type { RaceData } from "../lib/types";
import { useSiteJson } from "../lib/useJson";

/** Short loop of the replay: the wear belief for one compound narrowing lap by lap. */
export default function HomeLoop() {
  const race = useSiteJson<RaceData>("races/2026-21.json");
  const [lap, setLap] = useState(1);
  const [playing, setPlaying] = useState(false);
  const n = race.data?.wear.length ?? 0;

  useEffect(() => {
    if (typeof window.matchMedia === "function" && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setPlaying(true);
    }
  }, []);
  useEffect(() => {
    if (!playing || n === 0) return;
    const t = setInterval(() => setLap((l) => (l >= n ? 1 : l + 1)), 350);
    return () => clearInterval(t);
  }, [playing, n]);

  if (race.error) return <ErrorBox message={race.error} />;
  if (!race.data) return <Loading what="replay preview" />;
  return (
    <div className="rounded border border-line bg-panel p-4">
      <p className="font-semibold">
        {race.data.season} {race.data.event_name}: wear belief for MEDIUM tyres, lap {lap}
      </p>
      <WearChart wear={race.data.wear} compound="MEDIUM" lap={lap} />
      <button type="button" onClick={() => setPlaying((p) => !p)} aria-pressed={playing}>
        {playing ? "Pause" : "Play"} loop
      </button>
    </div>
  );
}
