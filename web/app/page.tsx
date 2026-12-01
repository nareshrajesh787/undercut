import Link from "next/link";
import HomeLoop from "../components/HomeLoop";
import { Empty } from "../components/States";
import { fmt, loadSummary } from "../lib/data";

export default function Home() {
  const s = loadSummary();
  const latest = s.track_record[s.track_record.length - 1];
  return (
    <>
      <h1>Undercut: race strategy as a probability, scored in public</h1>
      <p className="mt-2 text-muted">
        A Bayesian lap-time model, a safety-car-aware pit optimizer and forecasts that are registered before the race and
        scored afterwards. The engine also runs in your browser.
      </p>

      <section aria-labelledby="headline" className="mt-6">
        <h2 id="headline" className="!mt-0">Headline numbers</h2>
        <dl className="mt-2 grid gap-3 sm:grid-cols-2">
          <div className="rounded border border-line bg-panel p-4">
            <dt className="text-sm text-muted">Remaining-time error at the 0.5 cutoff, median per race (M1)</dt>
            <dd className="text-3xl font-semibold">{fmt(s.headline.m1_remaining_time_error_50_s)} s</dd>
            <dd className="text-sm text-muted">Backtest over {fmt(s.headline.n_eval_races)} races. Not a pre-registered forecast.</dd>
          </div>
          <div className="rounded border border-line bg-panel p-4">
            <dt className="text-sm text-muted">Pre-registered forecasts scored</dt>
            <dd className="text-3xl font-semibold">{fmt(s.headline.n_forecasts_counted)}</dd>
            <dd className="text-sm text-muted">Dry runs are listed separately and never counted.</dd>
          </div>
        </dl>
      </section>

      <section aria-labelledby="latest" className="mt-6">
        <h2 id="latest">Latest forecast and score</h2>
        {latest ? (
          <p>See the <Link href="/track-record/">track record</Link>.</p>
        ) : (
          <Empty>No pre-registered forecasts scored yet. The first one is registered before a race, then scored by a job that only writes after it.</Empty>
        )}
      </section>

      <section aria-labelledby="loop" className="mt-6">
        <h2 id="loop">Replay preview</h2>
        <HomeLoop />
        <p className="mt-2"><Link href="/replay/">Open the full replay</Link> or <Link href="/sandbox/">build your own plan</Link>.</p>
      </section>
    </>
  );
}
