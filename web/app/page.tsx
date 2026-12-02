import { Accent } from "../components/ui";
import Link from "next/link";
import Hero from "../components/Hero";
import { Empty } from "../components/States";
import { Legend } from "../components/ui";
import { fmt, loadSummary } from "../lib/data";

const TOOLS = [
  ["/replay/", "Replay a race", "Step through a race lap by lap. See each driver's tyres, the pit advice for that lap and how sure the wear estimate is."],
  ["/sandbox/", "Plan a pit stop", "Place your own stops on a strategy wall and race the plan against the optimal policy, with safety cars drawn at random."],
  ["/degradation/", "Compare tyre wear", "See how fast each compound wears, by era and by circuit, as measured in the lap data."],
] as const;

export default function Home() {
  const s = loadSummary();
  const latest = s.track_record[s.track_record.length - 1];
  return (
    <Accent accent="#ff8f7a">
      <Hero />

      <section aria-labelledby="scores" className="sec">
        <h2 id="scores">How well it forecasts</h2>
        <dl>
          <div>
            <dt className="label">Remaining-time error at the half-race cutoff, median per race (model M1)</dt>
            <dd className="stat-num mt-2 text-7xl sm:text-8xl">{fmt(s.headline.m1_remaining_time_error_50_s)} <span className="text-4xl text-muted">s</span></dd>
            <dd className="mt-2 text-muted">A backtest over {fmt(s.headline.n_eval_races)} races. It is not a pre-registered forecast.</dd>
          </div>
          <div className="mt-8">
            <dt className="label">Pre-registered forecasts scored</dt>
            <dd className="stat-num mt-2 text-7xl sm:text-8xl">{fmt(s.headline.n_forecasts_counted)}</dd>
            <dd className="mt-2 text-muted">Dry runs are listed separately and never counted.</dd>
          </div>
        </dl>
        {latest ? (
          <p className="mt-6">Open the <Link href="/track-record/">track record</Link> for every scored forecast.</p>
        ) : (
          <div className="mt-6">
            <Empty>
              No pre-registered forecasts are scored yet. Each one is filed after qualifying and before the start, then scored by a
              separate job after the race. Until then, read the <Link href="/track-record/">backtest error gallery</Link>.
            </Empty>
          </div>
        )}
      </section>

      <section aria-labelledby="tools" className="sec">
        <h2 id="tools">Try it</h2>
        <ul className="!mt-0">
          {TOOLS.map(([href, title, text]) => (
            <li key={href} className="!max-w-none">
              <Link href={href} className="row-link lg:grid-cols-[1fr_1.1fr]">
                <span className="row-title">{title}</span>
                <span className="text-muted">{text}</span>
              </Link>
            </li>
          ))}
        </ul>
      </section>
    </Accent>
  );
}
