import Link from "next/link";
import Home from "../components/home/Home";
import { Empty } from "../components/States";
import { Accent, Paper } from "../components/ui";
import { fmt, loadDeg, loadParams, loadRace, loadSummary } from "../lib/data";

const TOOLS = [
  ["/replay/", "Replay a race", "Step through a race lap by lap. See every driver's stints, the pit advice for that lap and how sure the wear estimate is."],
  ["/sandbox/", "Plan a pit stop", "Place your own stops on a strategy wall and compare the plan with the optimal policy, with safety cars drawn at random."],
  ["/degradation/", "Compare tyre wear", "See how fast each compound wears, by era and by circuit, as measured in the lap data."],
  ["/track-record/", "Read the track record", "Every pre-registered forecast against what happened, and the backtest races where the model missed most."],
] as const;

export default function Page() {
  const s = loadSummary();
  const n = s.headline.n_forecasts_counted;
  return (
    <Accent accent="#ff8f7a" paper="#a8321f">
      <Home
        race={loadRace("2025-24")}
        params={loadParams("2025-24")}
        eras={loadDeg().by_era}
        lapModels={s.lap_models}
        nRaces={s.headline.n_eval_races}
        nCounted={n}
      />
      <Paper>
        <section aria-labelledby="try">
          <h2 id="try" className="!mt-0">Try it yourself</h2>
          <ul className="!mt-2">
            {TOOLS.map(([href, title, text]) => (
              <li key={href} className="!max-w-none">
                <Link href={href} className="row-link lg:grid-cols-[1fr_1.2fr]">
                  <span className="row-title">{title}</span>
                  <span className="text-muted">{text}</span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
        <section aria-labelledby="all-scores" className="mt-12">
          <h2 id="all-scores">Every backtest score</h2>
          <p className="fine !mt-0">
            Median across {fmt(s.headline.n_eval_races)} past races, at three cutoffs (the share of the race the model has seen). Backtests, not
            pre-registered forecasts.
          </p>
          <div className="tbl-wrap mt-3" tabIndex={0} role="region" aria-label="Backtest scores by model and cutoff">
            <table className="stack">
              <caption className="sr-only">Lap forecast accuracy by model and cutoff</caption>
              <thead>
                <tr>
                  <th scope="col">Model</th>
                  <th scope="col" className="num">Cutoff</th>
                  <th scope="col" className="num">Lap error (s)</th>
                  <th scope="col" className="num">Remaining-time error (s)</th>
                  <th scope="col" className="num">80% interval coverage</th>
                </tr>
              </thead>
              <tbody>
                {s.lap_models.map((r) => (
                  <tr key={r.model + r.cutoff}>
                    <th scope="row">{r.model}</th>
                    <td className="num" data-label="Cutoff">{r.cutoff}</td>
                    <td className="num" data-label="Lap error (s)">{r.median_lap_rmse_s}</td>
                    <td className="num" data-label="Remaining-time error (s)">{r.median_remaining_time_medae_s}</td>
                    <td className="num" data-label="80% interval coverage">{fmt(r.pooled_coverage_80)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {n === 0 && (
            <div className="mt-6">
              <Empty>
                No pre-registered forecasts are scored yet. Each one is filed after qualifying and before the start, then scored by a
                separate job after the race. Until then, read the <Link href="/track-record/">backtest error gallery</Link>.
              </Empty>
            </div>
          )}
        </section>
      </Paper>
    </Accent>
  );
}
