import Link from "next/link";
import Hero from "../components/Hero";
import HomeLoop from "../components/HomeLoop";
import { Empty } from "../components/States";
import { Legend } from "../components/ui";
import { fmt, loadSummary } from "../lib/data";

const FEATURES = [
  ["/replay/", "Replay", "Scrub a race lap by lap. Cars circulate a stylised loop, tyres change and the wear belief tightens."],
  ["/sandbox/", "Sandbox", "Build a pit plan on the strategy wall and race it against the optimal policy, in your browser."],
  ["/degradation/", "Degradation", "How fast each compound wears, by era and by circuit, as realized in the data."],
] as const;

export default function Home() {
  const s = loadSummary();
  const latest = s.track_record[s.track_record.length - 1];
  return (
    <>
      <Hero />

      <section aria-labelledby="headline" className="mt-8">
        <h2 id="headline" className="!mt-0">Headline numbers</h2>
        <dl className="mt-3 grid gap-4 sm:grid-cols-2">
          <div className="card lift kerb-top pt-6 reveal" style={{ animationDelay: "0.1s" }}>
            <dt className="text-sm text-muted">Remaining-time error at the 0.5 cutoff, median per race (M1)</dt>
            <dd className="stat-num mt-2 text-6xl text-accent sm:text-7xl">{fmt(s.headline.m1_remaining_time_error_50_s)} <span className="text-3xl text-ink">s</span></dd>
            <dd className="mt-3 text-sm text-muted">Backtest over {fmt(s.headline.n_eval_races)} races. Not a pre-registered forecast.</dd>
          </div>
          <div className="card lift kerb-top pt-6 reveal" style={{ animationDelay: "0.2s" }}>
            <dt className="text-sm text-muted">Pre-registered forecasts scored</dt>
            <dd className="stat-num mt-2 text-6xl text-hot sm:text-7xl">{fmt(s.headline.n_forecasts_counted)}</dd>
            <dd className="mt-3 text-sm text-muted">Dry runs are listed separately and never counted.</dd>
          </div>
        </dl>
      </section>

      <section aria-labelledby="latest" className="mt-8">
        <h2 id="latest">Latest forecast and score</h2>
        {latest ? (
          <p>See the <Link href="/track-record/">track record</Link>.</p>
        ) : (
          <Empty>No pre-registered forecasts scored yet. The first one is registered before a race, then scored by a job that only writes after it.</Empty>
        )}
      </section>

      <section aria-labelledby="loop" className="mt-8">
        <h2 id="loop">Replay preview</h2>
        <HomeLoop />
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <span className="text-sm text-muted">Tyre key</span>
          <Legend />
        </div>
      </section>

      <section aria-labelledby="explore" className="mt-8">
        <h2 id="explore">Pit wall</h2>
        <ul className="!mt-3 grid gap-4 sm:grid-cols-3">
          {FEATURES.map(([href, title, text], i) => (
            <li key={href}>
              <Link href={href} className="card lift block h-full text-ink no-underline hover:text-ink">
                <span className="eyebrow">Bay {i + 1}</span>
                <span className="mt-1 block font-display text-2xl font-extrabold uppercase italic">{title}</span>
                <span className="mt-2 block text-sm text-muted">{text}</span>
                <span className="mt-3 block font-bold text-accent" aria-hidden="true">Go &rarr;</span>
              </Link>
            </li>
          ))}
        </ul>
      </section>
    </>
  );
}
