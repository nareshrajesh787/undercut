// Port of src/undercut/strategy/sim.py (SPEC §7.2): run the DP policy on sampled track-state
// paths. Seeded with mulberry32, so results are reproducible but not bit-identical to numpy.
import { initialDistribution, transitionMatrix } from "./dp";
import { STAY, stateIndex } from "./types";
import type { DPProblem, DPSolution, SimResult, Stop } from "./types";

export function mulberry32(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function permutation(k: number, rand: () => number): Int32Array {
  const p = new Int32Array(k);
  for (let i = 0; i < k; i++) p[i] = i;
  for (let i = k - 1; i > 0; i--) {
    const j = Math.floor(rand() * (i + 1));
    const t = p[i] as number;
    p[i] = p[j] as number;
    p[j] = t;
  }
  return p;
}

/**
 * Track-state paths, shape (n_scenarios, N) flattened row-major. Uniforms are stratified within
 * each group of scenarios that share the previous state (as in sim.py).
 */
export function samplePaths(problem: DPProblem, nScenarios: number, seed: number): Uint8Array {
  const rand = mulberry32(seed);
  const n = problem.total_laps;
  const paths = new Uint8Array(nScenarios * n);
  const s = new Uint8Array(nScenarios);
  const u = new Float64Array(nScenarios);
  for (let i = 0; i < n; i++) {
    for (let g = 0; g < 3; g++) {
      const idx: number[] = [];
      for (let q = 0; q < nScenarios; q++) if (s[q] === g) idx.push(q);
      const k = idx.length;
      const perm = permutation(k, rand);
      for (let j = 0; j < k; j++) u[idx[j] as number] = ((perm[j] as number) + rand()) / Math.max(k, 1);
    }
    const t = i === 0 ? null : transitionMatrix(problem.hazard, i);
    const cum0 = i === 0 ? cumulative(initialDistribution(problem.hazard)) : null;
    const next = new Uint8Array(nScenarios);
    for (let q = 0; q < nScenarios; q++) {
      const cum = cum0 ?? cumulative((t as number[][])[s[q] as number] as number[]);
      let st = 0;
      for (let j = 0; j < 3; j++) if ((u[q] as number) >= (cum[j] as number)) st++;
      next[q] = Math.min(st, 2);
      paths[q * n + i] = next[q] as number;
    }
    s.set(next);
  }
  return paths;
}

function cumulative(p: number[]): number[] {
  let acc = 0;
  return p.map((x) => (acc += x));
}

export function percentile(sorted: Float64Array, q: number): number {
  const pos = ((sorted.length - 1) * q) / 100;
  const lo = Math.floor(pos);
  const hi = Math.ceil(pos);
  return (sorted[lo] as number) + ((sorted[hi] as number) - (sorted[lo] as number)) * (pos - lo);
}

function summarise(total: Float64Array, stops: Int32Array): SimResult {
  const sorted = Float64Array.from(total).sort();
  return {
    timesS: total,
    nStops: stops,
    p10S: percentile(sorted, 10),
    p50S: percentile(sorted, 50),
    p90S: percentile(sorted, 90),
  };
}

function lapTime(p: DPProblem, c: number, a: number, i: number): number {
  return (((p.lap_time_s[c] as number[][])[Math.min(a, p.a_max - 1)]) as number[])[i] as number;
}

/** Closed-loop policy on given track-state paths. */
export function simulatePolicy(
  problem: DPProblem,
  solution: DPSolution,
  paths: Uint8Array,
  nScenarios: number,
): SimResult {
  const n = problem.total_laps;
  const total = new Float64Array(nScenarios);
  const stops = new Int32Array(nScenarios);
  const dims = { a_max: problem.a_max, compounds: problem.compounds };
  for (let q = 0; q < nScenarios; q++) {
    let c = problem.start_compound;
    let a = problem.start_age;
    let m = 1 << c;
    let t = 0;
    for (let i = 0; i < n; i++) {
      const s = paths[q * n + i] as number;
      const act = solution.policy[stateIndex(dims, i, c, Math.min(a, problem.a_max), m, s)] as number;
      if (act !== STAY) {
        t += problem.pit_loss_s[s] as number;
        stops[q] = (stops[q] as number) + 1;
        c = act;
        m |= 1 << act;
        a = 0;
      }
      t += lapTime(problem, c, a, i) + (problem.slowdown_s[s] as number);
      a += 1;
    }
    total[q] = t;
  }
  return summarise(total, stops);
}

/** A fixed plan (open loop) on the same paths: stops are executed whatever the track state. */
export function simulatePlan(
  problem: DPProblem,
  stopsPlan: Stop[],
  paths: Uint8Array,
  nScenarios: number,
): SimResult {
  const n = problem.total_laps;
  const total = new Float64Array(nScenarios);
  const stops = new Int32Array(nScenarios);
  const byLap = new Map(stopsPlan.map((s) => [s.lap, s.compound]));
  for (let q = 0; q < nScenarios; q++) {
    let c = problem.start_compound;
    let a = problem.start_age;
    let t = 0;
    for (let i = 0; i < n; i++) {
      const s = paths[q * n + i] as number;
      const k = byLap.get(i + 1);
      if (k !== undefined && i >= 1) {
        t += problem.pit_loss_s[s] as number;
        stops[q] = (stops[q] as number) + 1;
        c = k;
        a = 0;
      }
      t += lapTime(problem, c, a, i) + (problem.slowdown_s[s] as number);
      a += 1;
    }
    total[q] = t;
  }
  return summarise(total, stops);
}

export function simulate(
  problem: DPProblem,
  solution: DPSolution,
  nScenarios: number,
  seed: number,
): SimResult {
  return simulatePolicy(problem, solution, samplePaths(problem, nScenarios, seed), nScenarios);
}
