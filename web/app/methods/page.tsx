import type { Metadata } from "next";
import { Accent, PageHead } from "../../components/ui";
import { fmt, loadSummary } from "../../lib/data";

export const metadata: Metadata = { title: "Methods and model card" };

const REPO = "https://github.com/nareshrajesh787/undercut/blob/main";

export default function Page() {
  const s = loadSummary();
  return (
    <Accent accent="#5ccfb4">
      <PageHead title="Methods and model card">
        <p className="!mt-0">What the numbers on this site are, where they come from and what they do not show.</p>
      </PageHead>
      <section className="sec">
      <h2>Data and attribution</h2>
      <ul className="bullets">
        <li>
          Session-level timing data from the TracingInsights repositories on GitHub (Apache-2.0), 2022 to 2026, pinned by commit.
          Only session JSON is used. No telemetry, images, radio or team material.
        </li>
        <li>FastF1 (MIT) is a local cross-check only. Source credit is due to both projects.</li>
        <li>Joins use the circuit key, never the event name: a 2026 race can carry another circuit&apos;s name.</li>
        <li>
          This site is unofficial, non-commercial and not affiliated with Formula 1, the FIA, Pirelli or any team. Drivers appear as
          three-letter codes.
        </li>
        <li>Details: <a href={`${REPO}/docs/data_card.md`}>data card</a>.</li>
      </ul>
      </section>
      <section className="sec">
      <h2>Models</h2>
      <ul className="bullets card">
        <li><strong>M0 and M0b</strong>: baselines. M0b adds driver and compound structure without the shared prior.</li>
        <li>
          <strong>M1</strong>: Bayesian linear lap-time model with a Gaussian prior from earlier races only. New laps update it in
          closed form (conjugate update, SPEC §6.1). The replay wear band is this posterior.
        </li>
        <li><strong>M2</strong>: pit-loss distribution by circuit and track state (SPEC §6.2).</li>
        <li><strong>M3</strong>: safety-car and virtual-safety-car hazard per lap with geometric exits (SPEC §6.2).</li>
        <li>
          <strong>Strategy DP</strong>: closed-loop dynamic program over tyre, age, compounds used and track state (SPEC §7.1).
          The TypeScript port runs in a web worker and is tested against Python golden cases.
        </li>
        <li><strong>Simulator</strong>: runs the policy on seeded track-state paths (SPEC §7.2). The browser uses its own seeded generator.</li>
      </ul>
      </section>
      <section className="sec">
      <h2>Evaluation so far</h2>
      <p className="text-sm text-muted">
        Median over races of per-race metrics, from reports/summary_lap.csv. Cutoff is the fraction of race distance seen.
        Backtests, not pre-registered forecasts.
      </p>
      <div className="tbl-wrap" tabIndex={0} role="region" aria-label="Lap forecast results table">
        <table>
          <caption className="sr-only">Lap forecast accuracy by model and cutoff</caption>
          <thead>
            <tr>
              <th scope="col">Model</th><th scope="col" className="num">Cutoff</th>
              <th scope="col" className="num">Lap RMSE (s)</th><th scope="col" className="num">Remaining-time error (s)</th>
              <th scope="col" className="num">Interval coverage</th>
            </tr>
          </thead>
          <tbody>
            {s.lap_models.map((r) => (
              <tr key={r.model + r.cutoff}>
                <td>{r.model}</td><td className="num">{r.cutoff}</td><td className="num">{r.median_lap_rmse_s}</td>
                <td className="num">{r.median_remaining_time_medae_s}</td><td className="num">{fmt(r.pooled_coverage_80)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <h3>Hazard model</h3>
      <ul className="bullets card">
        {s.hazard.map((h) => (<li key={h.model}>{h.model}: pooled log-loss {h.pooled_log_loss}</li>))}
      </ul>
      <p>Full tables and plots: <a href={`${REPO}/reports/summary.md`}>reports/summary.md</a>, <a href={`${REPO}/reports/era_shift.md`}>era shift</a>.</p>
      </section>
      <section className="sec">
      <h2>Limitations</h2>
      <ul className="bullets card">
        <li>Backtests are not forecasts. Only pre-registered, later-scored forecasts count toward the track record.</li>
        <li>2026 has new energy-management rules, so wear and pace shift between eras. The degradation page shows this directly.</li>
        <li>The optimizer models one car against a track state it cannot change. It does not model traffic, rivals&apos; pit calls or team orders.</li>
        <li>Wet and red-flagged races are out of scope or flagged.</li>
        <li>The sandbox has no tyre-cliff term and uses the same pre-race parameters as the replay, so its absolute times are indicative.</li>
        <li>Counterfactuals are model estimates, shown with their scenario spread, not facts about what would have happened.</li>
        <li>Team-level deviations in tyre wear are not exported yet.</li>
      </ul>
      </section>
    </Accent>
  );
}
