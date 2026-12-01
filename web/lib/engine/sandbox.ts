// Sandbox problem builder (SPEC §10.3): lap times from the exported params, as in
// src/undercut/forecast/build.py `lap_time_tensor` (no cliff term: not exported in params).
import { simulatePlan, simulatePolicy, samplePaths } from "./sim";
import { solve } from "./dp";
import type { DPProblem, DPSolution, HazardSpec, Stop } from "./types";

export interface SandboxParams {
  season: number;
  round: number;
  circuit_name: string;
  total_laps: number;
  compounds: string[];
  level_s: number;
  delta_s: number[];
  beta_s_per_lap: number[];
  phi_s_per_lap: number;
  slowdown_s: number[];
  pit_loss_s: number[];
  hazard: HazardSpec;
}

export function buildProblem(p: SandboxParams, startCompound: number): DPProblem {
  const n = p.total_laps;
  const aMax = n;
  const lap = (i: number) => i + 1 - (n + 1) / 2;
  const lt = p.compounds.map((_, c) =>
    Array.from({ length: aMax }, (_, a) =>
      Array.from(
        { length: n },
        (_, i) =>
          p.level_s + (p.delta_s[c] as number) + (p.beta_s_per_lap[c] as number) * a + p.phi_s_per_lap * lap(i),
      ),
    ),
  );
  return {
    total_laps: n,
    compounds: p.compounds,
    a_max: aMax,
    lap_time_s: lt,
    slowdown_s: p.slowdown_s,
    pit_loss_s: p.pit_loss_s,
    hazard: p.hazard,
    start_compound: startCompound,
    start_age: 0,
    min_dry_compounds: 2,
  };
}

export interface SandboxRequest {
  params: SandboxParams;
  startCompound: number;
  stops: Stop[];
  nScenarios: number;
  seed: number;
}

export interface SandboxResult {
  optimalPlan: Stop[];
  expectedOptimalS: number;
  openLoopS: number;
  scOptionValueS: number;
  userExpectedS: number;
  userTimesS: number[];
  optimalTimesS: number[];
  userP10S: number;
  userP50S: number;
  userP90S: number;
  optP50S: number;
  gapToOptimalS: number;
  probUserFastest: number;
  lapTrace: number[];
  valid: boolean;
  reason: string;
}

export function runSandbox(req: SandboxRequest): SandboxResult {
  const problem = buildProblem(req.params, req.startCompound);
  const sol: DPSolution = solve(problem);
  const paths = samplePaths(problem, req.nScenarios, req.seed);
  const opt = simulatePolicy(problem, sol, paths, req.nScenarios);
  const stops = [...req.stops].sort((a, b) => a.lap - b.lap);
  const used = new Set([req.startCompound, ...stops.map((s) => s.compound)]);
  const bad = stops.find((s) => s.lap < 2 || s.lap > problem.total_laps);
  const valid = used.size >= 2 && !bad;
  const reason = bad
    ? "Each stop must be on a lap between 2 and the last lap."
    : used.size < 2
      ? "A dry race needs at least two different compounds."
      : "";
  const user = simulatePlan(problem, stops, paths, req.nScenarios);
  let wins = 0;
  let sum = 0;
  let sumOpt = 0;
  for (let q = 0; q < req.nScenarios; q++) {
    if ((user.timesS[q] as number) < (opt.timesS[q] as number)) wins++;
    sum += user.timesS[q] as number;
    sumOpt += opt.timesS[q] as number;
  }
  // Green-flag lap trace of the user plan.
  const trace: number[] = [];
  let c = req.startCompound;
  let a = 0;
  const byLap = new Map(stops.map((s) => [s.lap, s.compound]));
  for (let i = 0; i < problem.total_laps; i++) {
    const k = byLap.get(i + 1);
    let t = 0;
    if (k !== undefined) {
      c = k;
      a = 0;
      t += problem.pit_loss_s[0] as number;
    }
    t += ((problem.lap_time_s[c] as number[][])[Math.min(a, problem.a_max - 1)] as number[])[i] as number;
    trace.push(t);
    a += 1;
  }
  return {
    optimalPlan: sol.greenPlan,
    expectedOptimalS: sol.expectedTimeS,
    openLoopS: sol.openLoopTimeS,
    scOptionValueS: sol.scOptionValueS,
    userExpectedS: sum / req.nScenarios,
    userTimesS: Array.from(user.timesS),
    optimalTimesS: Array.from(opt.timesS),
    userP10S: user.p10S,
    userP50S: user.p50S,
    userP90S: user.p90S,
    optP50S: opt.p50S,
    gapToOptimalS: (sum - sumOpt) / req.nScenarios,
    probUserFastest: wins / req.nScenarios,
    lapTrace: trace,
    valid,
    reason,
  };
}
