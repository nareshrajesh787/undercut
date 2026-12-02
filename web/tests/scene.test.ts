import { describe, expect, it } from "vitest";
import { compoundMix, pct, pitBlend, pitsOnLap, trainPhase } from "../lib/scene";

const stints = [
  { compound: "SOFT", start_lap: 1, end_lap: 10 },
  { compound: "HARD", start_lap: 11, end_lap: 30 },
];

describe("scene helpers", () => {
  it("finds pit laps only between stints", () => {
    expect(pitsOnLap(stints, 10)).toBe(true);
    expect(pitsOnLap(stints, 30)).toBe(false);
    expect(pitsOnLap(stints, 5)).toBe(false);
  });
  it("blends into the pit lane near the end of the pit lap and out at the start of the next", () => {
    expect(pitBlend(0.5, true, false)).toBe(0);
    expect(pitBlend(0.97, true, false)).toBe(1);
    expect(pitBlend(0.01, false, true)).toBe(1);
    expect(pitBlend(0.5, false, true)).toBe(0);
  });
  it("squeezing the train brings cars closer together", () => {
    const wide = trainPhase(0, 3, 1) - trainPhase(5, 3, 1);
    const tight = trainPhase(0, 3, 0.4) - trainPhase(5, 3, 0.4);
    expect(Math.abs(tight)).toBeLessThan(Math.abs(wide));
  });
  it("counts the compound mix", () => {
    const m = compoundMix([{ stints }, { stints: [{ compound: "HARD", start_lap: 1, end_lap: 30 }] }], 5);
    expect(m.SOFT).toBe(0.5);
    expect(m.HARD).toBe(0.5);
    expect(compoundMix([{ stints }], 99)).toEqual({});
  });
  it("percent of a maximum", () => {
    expect(pct(5, 10)).toBe(50);
    expect(pct(5, 0)).toBe(0);
  });
});
