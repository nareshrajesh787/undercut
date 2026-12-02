"use client";
import type { CSSProperties, KeyboardEvent } from "react";
import { colorOf, INK_ON_FILL, letterOf, nameOf } from "../lib/compound";
import type { RaceData } from "../lib/types";

/**
 * The strategist's chart: one bar per driver, coloured by compound, with a break at every pit stop.
 * Safety-car and virtual-safety-car periods are shaded and the selected lap is a vertical line.
 * Interactive when `onSelect` is given (rows are a radio group); otherwise it is a picture.
 */
export default function FieldChart({
  race, lap = null, reveal = 1, selected = null, onSelect, rowH = 22, label,
}: {
  race: RaceData;
  lap?: number | null;
  reveal?: number;
  selected?: string | null;
  onSelect?: (code: string) => void;
  rowH?: number;
  label?: string;
}) {
  const n = race.total_laps;
  const x = (l: number) => `${((l - 1) / n) * 100}%`;
  const w = (a: number, b: number) => `${((b - a + 1) / n) * 100}%`;
  const interactive = !!onSelect;
  const codes = race.drivers.map((d) => d.driver);
  const move = (e: KeyboardEvent, i: number) => {
    const d = e.key === "ArrowDown" || e.key === "ArrowRight" ? 1 : e.key === "ArrowUp" || e.key === "ArrowLeft" ? -1 : 0;
    if (!d || !onSelect) return;
    e.preventDefault();
    const j = (i + d + codes.length) % codes.length;
    onSelect(codes[j]!);
    (e.currentTarget.parentElement?.querySelectorAll<HTMLElement>('[role="radio"]')[j])?.focus();
  };
  const summary = `${race.season} ${race.event_name}: stints for ${codes.length} drivers over ${n} laps, coloured by tyre compound.`;
  const clip: CSSProperties = { clipPath: `inset(0 ${(1 - reveal) * 100}% 0 0)` };

  return (
    <div className="relative" role={interactive ? "radiogroup" : "img"} aria-label={label ?? summary}>
      <div className="pointer-events-none absolute inset-y-0 right-0 left-[3.4rem]" aria-hidden="true">
        {race.neutralizations.map((nz, i) => (
          <div
            key={i}
            className="absolute inset-y-0"
            style={{
              left: x(nz.start_lap), width: w(nz.start_lap, nz.end_lap),
              background: nz.type === "SC" ? "rgba(242,185,29,0.30)" : "rgba(242,185,29,0.14)",
              borderLeft: "1px solid rgba(242,185,29,0.8)", borderRight: "1px solid rgba(242,185,29,0.8)",
            }}
          />
        ))}
      </div>
      <ul className="!mt-0 flex flex-col gap-px">
        {race.drivers.map((d, i) => {
          const on = selected === d.driver;
          const inner = (
            <>
              <span className="field-code">{d.driver}</span>
              <span className="relative block" style={{ height: rowH - 8 }}>
                <span className="absolute inset-0" style={clip}>
                  {d.stints.map((s, k) => {
                    const last = k === d.stints.length - 1;
                    return (
                      <span
                        key={k}
                        className="absolute inset-y-0 flex items-center overflow-hidden pl-1 text-[0.65rem] font-bold leading-none"
                        style={{
                          left: x(s.start_lap), width: w(s.start_lap, s.end_lap), background: colorOf(s.compound), color: INK_ON_FILL,
                          boxShadow: last ? undefined : "inset -2px 0 0 #10141b", borderRadius: k === 0 ? "3px 0 0 3px" : last ? "0 3px 3px 0" : 0,
                        }}
                      >
                        {s.end_lap - s.start_lap > 5 && rowH >= 20 ? letterOf(s.compound) : ""}
                      </span>
                    );
                  })}
                </span>
              </span>
            </>
          );
          return (
            <li key={d.driver} className="!max-w-none" style={{ height: rowH }}>
              {interactive ? (
                <button
                  type="button"
                  role="radio"
                  aria-checked={on}
                  tabIndex={(selected ? on : i === 0) ? 0 : -1}
                  onClick={() => onSelect!(d.driver)}
                  onKeyDown={(e) => move(e, i)}
                  aria-label={`${d.driver}: ${d.stints.map((s) => `${nameOf(s.compound)} laps ${s.start_lap} to ${s.end_lap}`).join(", then ")}`}
                  className="field-row !min-h-0"
                  style={{ height: rowH }}
                >
                  {inner}
                </button>
              ) : (
                <div className="field-row" style={{ height: rowH }}>{inner}</div>
              )}
            </li>
          );
        })}
      </ul>
      <div className="pointer-events-none absolute inset-y-0 right-0 left-[3.4rem]" aria-hidden="true">
        {reveal < 1 && (
          <div className="absolute inset-y-0 w-px" style={{ left: `${reveal * 100}%`, background: "#ece8df", boxShadow: "0 0 12px 2px rgba(236,232,223,0.65)" }} />
        )}
        {lap !== null && (
          <div className="absolute inset-y-[-3px] w-0.5" style={{ left: x(lap + 1), background: "#ece8df", boxShadow: "0 0 10px rgba(236,232,223,0.6)" }} />
        )}
      </div>
      <div className="relative ml-[3.4rem] mt-1 flex justify-between text-[0.75rem] text-muted" aria-hidden="true">
        <span>Lap 1</span>
        {race.neutralizations.length > 0 && <span className="hidden text-amber sm:inline">Shaded: safety car and virtual safety car</span>}
        <span>Lap {n}</span>
      </div>
    </div>
  );
}
