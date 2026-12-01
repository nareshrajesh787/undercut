// Mirrors src/undercut/types.py (SPEC §7.1). Index conventions and DP semantics are pinned in
// that module's docstring: laps are 1-indexed in prose, arrays 0-indexed (lap t at index t - 1);
// tyre age a counts laps already run on the tyre at the start of a lap.

export const STAY = -1;

export const TrackState = { GREEN: 0, SC: 1, VSC: 2 } as const;

export interface HazardSpec {
  sc_entry: number[];
  vsc_entry: number[];
  sc_exit: number;
  vsc_exit: number;
}

/** `lap_time_s` has shape (C, a_max, N): green-flag time of lap t on compound c at age a. */
export interface DPProblem {
  total_laps: number;
  compounds: string[];
  a_max: number;
  lap_time_s: number[][][];
  slowdown_s: number[];
  pit_loss_s: number[];
  hazard: HazardSpec;
  start_compound: number;
  start_age: number;
  min_dry_compounds: number;
}

export interface Stop {
  lap: number;
  compound: number;
}

export interface DPSolution {
  expectedTimeS: number;
  /** Flattened C-order, shape (N, C, a_max + 1, 2^C, 3). STAY or compound index. */
  policy: Int8Array;
  greenPlan: Stop[];
  openLoopTimeS: number;
  scOptionValueS: number;
  stopFamilyS: Record<number, number>;
  /** Flattened (N, a_max + 1) booleans as 0/1. */
  scReaction: Uint8Array;
  vscReaction: Uint8Array;
}

export interface SimResult {
  timesS: Float64Array;
  nStops: Int32Array;
  p10S: number;
  p50S: number;
  p90S: number;
}

/** Index into a flattened (N, C, A+1, M, 3) array. */
export function stateIndex(
  p: Pick<DPProblem, "a_max" | "compounds">,
  i: number,
  c: number,
  a: number,
  m: number,
  s: number,
): number {
  const cn = p.compounds.length;
  const mn = 1 << cn;
  return ((((i * cn + c) * (p.a_max + 1) + a) * mn + m) * 3) + s;
}
