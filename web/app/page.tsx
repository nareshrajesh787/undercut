import Link from "next/link";
import HomeDark from "../components/home/Home";
import { Accent, Paper } from "../components/ui";
import { fmt, loadRace, loadSummary } from "../lib/data";
import { pct } from "../lib/scene";

const EXPLORE = [
  ["/replay/", "Replay a race", "Scrub through a real race lap by lap and see each driver's stints and pit advice."],
  ["/sandbox/", "Plan a pit stop", "Place your own stops and compare the plan with the best one."],
  ["/degradation/", "Compare tyre wear", "See how fast each tyre compound wears, by era and by circuit."],
  ["/track-record/", "Read the track record", "Every forecast against what happened, and the races it got most wrong."],
] as const;

const MODELS = [
  ["M0", "M0, plain baseline", "#566070"],
  ["M0b", "M0b, baseline with driver and compound structure", "#8d98aa"],
  ["M1", "M1, Bayesian lap-time model", "#5ccfb4"],
] as const;

export default function Page() {
  const s = loadSummary();
  const half = (m: string) => s.lap_models.find((r) => r.model === m && r.cutoff === 0.5)!.median_remaining_time_medae_s;
  const max = Math.max(...MODELS.map(([m]) => half(m)));
  return (
    <Accent accent="#ff8f7a" paper="#a8321f">
      <HomeDark race={loadRace("2025-24")} />
      <Paper>
        <section aria-labelledby="explore">
          <h2 id="explore" className="!mt-0">Explore</h2>
          <ul className="!mt-2">
            {EXPLORE.map(([href, title, text]) => (
              <li key={href} className="!max-w-none">
                <Link href={href} className="row-link lg:grid-cols-[1fr_1.2fr]">
                  <span className="row-title">{title}</span>
                  <span className="text-muted">{text}</span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
        <section aria-labelledby="evidence" className="mt-14 max-w-[44rem]">
          <h2 id="evidence">Does it work?</h2>
          <p className="!mt-0">
            Half way through a race, the model forecasts the time left. The bars show the typical miss in seconds, as the median over {fmt(s.headline.n_eval_races)} past races.
          </p>
          <ul className="!mt-4 flex flex-col gap-3">
            {MODELS.map(([m, name, color]) => (
              <li key={m} className="!max-w-none">
                <div className="flex justify-between gap-4 text-sm">
                  <span className={m === "M1" ? "font-bold" : ""}>{name}</span>
                  <span className="tnum font-semibold">{fmt(half(m))} s</span>
                </div>
                <div className="hbar mt-1 !h-4" role="img" aria-label={`${name}: ${half(m)} seconds`}>
                  <span style={{ width: `${pct(half(m), max)}%`, background: color, boxShadow: "inset 0 0 0 1px rgba(16,20,27,0.35)" }} />
                </div>
              </li>
            ))}
          </ul>
          <p className="mt-4">
            M1 barely beats M0b, and both are far ahead of the plain baseline M0.
            These are tests on past races, not forecasts made in advance. {fmt(s.headline.n_forecasts_counted)} advance forecasts have been scored so far.{" "}
            <Link href="/track-record/">See the track record.</Link>
          </p>
        </section>
      </Paper>
    </Accent>
  );
}
