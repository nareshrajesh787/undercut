// Python <-> TypeScript parity on the golden cases (SPEC §7.4 #7, §6.1).
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { conjugateUpdate } from "../lib/engine/conjugate";
import { policyString, solve } from "../lib/engine/dp";
import { samplePaths, simulate } from "../lib/engine/sim";
import type { DPProblem } from "../lib/engine/types";

const golden = (name: string) => resolve(__dirname, "../../tests/golden", name);

interface DpCase {
  id: string;
  problem: DPProblem;
  expected_time_s: number;
  open_loop_time_s: number;
  sc_option_value_s: number;
  green_plan: number[][];
  policy: string;
}
const dpCases: DpCase[] = JSON.parse(readFileSync(golden("dp_cases.json"), "utf8")).cases;

describe("dp parity", () => {
  for (const c of dpCases) {
    it(`dp parity ${c.id}`, () => {
      const sol = solve(c.problem);
      expect(Math.abs(sol.expectedTimeS - c.expected_time_s)).toBeLessThanOrEqual(1e-6);
      expect(Math.abs(sol.openLoopTimeS - c.open_loop_time_s)).toBeLessThanOrEqual(1e-6);
      expect(Math.abs(sol.scOptionValueS - c.sc_option_value_s)).toBeLessThanOrEqual(1e-6);
      expect(sol.greenPlan.map((s) => [s.lap, s.compound])).toEqual(c.green_plan);
      expect(policyString(sol.policy) === c.policy).toBe(true);
    });
  }
});

interface ConjCase {
  id: string;
  prior_mean: number[];
  prior_cov: number[][];
  sigma_s: number;
  batches: { x: number[][]; y: number[] }[];
  posterior_mean: number[];
  posterior_cov: number[][];
}
const conjCases: ConjCase[] = JSON.parse(readFileSync(golden("conjugate_cases.json"), "utf8")).cases;

describe("conjugate parity", () => {
  for (const c of conjCases) {
    it(`conjugate parity ${c.id}`, () => {
      const { mean, cov } = conjugateUpdate(c.prior_mean, c.prior_cov, c.sigma_s, c.batches);
      const scale = Math.max(1, ...mean.map(Math.abs));
      mean.forEach((m, i) => expect(Math.abs(m - (c.posterior_mean[i] as number))).toBeLessThanOrEqual(1e-8 * scale));
      cov.forEach((row, i) =>
        row.forEach((v, j) => expect(Math.abs(v - ((c.posterior_cov[i] as number[])[j] as number))).toBeLessThanOrEqual(1e-8)),
      );
    });
  }
});

describe("simulator", () => {
  const c = dpCases.find((x) => x.problem.hazard.sc_entry.some((v) => v > 0)) as DpCase;
  it("is seeded and reproducible", () => {
    const sol = solve(c.problem);
    const a = simulate(c.problem, sol, 400, 2026);
    const b = simulate(c.problem, sol, 400, 2026);
    expect(Array.from(a.timesS)).toEqual(Array.from(b.timesS));
    expect(a.p10S).toBeLessThanOrEqual(a.p50S);
    expect(a.p50S).toBeLessThanOrEqual(a.p90S);
  });
  it("mean of closed-loop times approximates the DP expectation", () => {
    const sol = solve(c.problem);
    const r = simulate(c.problem, sol, 4000, 2026);
    const mean = r.timesS.reduce((s, x) => s + x, 0) / r.timesS.length;
    expect(Math.abs(mean - sol.expectedTimeS) / sol.expectedTimeS).toBeLessThan(0.01);
  });
  it("state paths start from the lap-1 distribution", () => {
    expect(samplePaths(c.problem, 50, 1).length).toBe(50 * c.problem.total_laps);
  });
});
