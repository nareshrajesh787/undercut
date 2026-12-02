// Build-time loaders (server components only). Numbers are shown exactly as stored in
// site-data/ (CLAUDE.md #1); nothing here derives a new figure.
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import type { Deg, GalleryRace, RaceData, RaceIndexEntry, SiteParams, Summary } from "./types";

const root = resolve(process.cwd(), "..", "site-data");

function load<T>(rel: string): T {
  return JSON.parse(readFileSync(resolve(root, rel), "utf8")) as T;
}

export const loadSummary = () => load<Summary>("summary.json");
/** Error gallery (site-data/gallery.json). A missing file means an empty gallery. */
export function loadGallery(): GalleryRace[] {
  try {
    return load<{ races: GalleryRace[] }>("gallery.json").races;
  } catch {
    return [];
  }
}
export const loadDeg =() => load<Deg>("deg.json");
export const loadRaceIndex = () => load<{ races: RaceIndexEntry[] }>("races/index.json").races;

export { fmt } from "./format";

export const loadRace = (id: string) => load<RaceData>(`races/${id}.json`);
export const loadParams = (id: string) => load<SiteParams>(`params/${id}.json`);
