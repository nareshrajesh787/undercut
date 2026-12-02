import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { gapAt, simulate, type RaceParams, type Scenario } from "../lib/undercut";

const p = JSON.parse(readFileSync(resolve(__dirname, "../../site-data/params/2025-24.json"), "utf8")) as RaceParams;
const sc: Scenario = { laps: 16, startAge: 12, raceLap0: 14, rivalStopLap: 10, startGapS: 1.2, oldK: 1, newK: 1 };

describe("undercut illustration model", () => {
  it("stopping together changes nothing", () => {
    const o = simulate(p, sc, sc.rivalStopLap);
    expect(o.gapS[sc.laps]).toBeCloseTo(sc.startGapS, 9);
  });
  it("an earlier stop gains more from fresh tyres on the same compound", () => {
    const early = simulate(p, sc, 3).tyreGainS[sc.laps]!;
    const late = simulate(p, sc, 9).tyreGainS[sc.laps]!;
    expect(early).toBeGreaterThan(late);
  });
  it("interpolates the gap between laps", () => {
    const o = simulate(p, sc, 5);
    expect(gapAt(o, 2.5)).toBeCloseTo((o.gapS[2]! + o.gapS[3]!) / 2, 9);
  });
});
