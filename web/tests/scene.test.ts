import { describe, expect, it } from "vitest";
import { compoundMix, lapForProgress, neutralizedAt, pct, pitBlend, pitsOnLap, scrollProgress, trainPhase } from "../lib/scene";

const stints = [
  { compound: "SOFT", start_lap: 1, end_lap: 10 },
  { compound: "HARD", start_lap: 11, end_lap: 30 },
];

describe("scene helpers", () => {
  it("scroll progress runs 0 to 1 and clamps", () => {
    expect(scrollProgress(1000, 500, 800)).toBe(0);
    expect(scrollProgress(-1000, 500, 800)).toBe(1);
    expect(scrollProgress(440 - 250, 500, 800)).toBeCloseTo(0.5, 9);
  });
  it("maps progress to a 1-indexed lap", () => {
    expect(lapForProgress(0, 57)).toBe(1);
    expect(lapForProgress(1, 57)).toBe(57);
    expect(lapForProgress(0.5, 10)).toBe(6);
  });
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
  it("detects neutralization periods", () => {
    expect(neutralizedAt([{ type: "SC", start_lap: 17, end_lap: 25 }], 20)).toBe("SC");
    expect(neutralizedAt([{ type: "SC", start_lap: 17, end_lap: 25 }], 26)).toBeNull();
  });
  it("percent of a maximum", () => {
    expect(pct(5, 10)).toBe(50);
    expect(pct(5, 0)).toBe(0);
  });
});
