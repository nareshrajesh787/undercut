// Build-time loaders (server components only). Numbers are shown exactly as stored in
// site-data/ (CLAUDE.md #1); nothing here derives a new figure.
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import type { Deg, RaceIndexEntry, Summary } from "./types";

const root = resolve(process.cwd(), "..", "site-data");

function load<T>(rel: string): T {
  return JSON.parse(readFileSync(resolve(root, rel), "utf8")) as T;
}

export const loadSummary = () => load<Summary>("summary.json");
export const loadDeg = () => load<Deg>("deg.json");
export const loadRaceIndex = () => load<{ races: RaceIndexEntry[] }>("races/index.json").races;

/** Display a stored number without altering it. */
export function fmt(x: number | null | undefined): string {
  return x === null || x === undefined ? "n/a" : String(x);
}
