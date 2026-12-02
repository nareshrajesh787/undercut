import type { Metadata } from "next";
import { Empty } from "../../components/States";
import { PageHead } from "../../components/ui";
import { fmt, loadGallery, loadSummary } from "../../lib/data";

export const metadata: Metadata = { title: "Track record" };

const CAUSE_COLOR: Record<string, string> = {
  "safety car": "#ffb020",
  rain: "#86b9ea",
  "red flag": "#ff4d8d",
  "unusual strategy": "#b8f23a",
  unexplained: "#a4aecb",
};

function Table({ rows }: { rows: Record<string, unknown>[] }) {
  const cols = [...new Set(rows.flatMap((r) => Object.keys(r)))];
  return (
    <div className="card !p-0 overflow-x-auto" tabIndex={0} role="region" aria-label="Forecast table">
      <table>
        <thead><tr>{cols.map((c) => (<th scope="col" key={c}>{c}</th>))}</tr></thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>{cols.map((c) => (<td key={c}>{typeof r[c] === "object" ? JSON.stringify(r[c]) : String(r[c] ?? "n/a")}</td>))}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function Page() {
  const s = loadSummary();
  const gallery = loadGallery();
  const worst = Math.max(...gallery.map((g) => g.remaining_time_medae_s), 1);
  return (
    <>
      <PageHead eyebrow="Scorecard" title="Track record">
        <p className="!mt-0">
          Every pre-registered forecast against reality, in date order. A forecast file is written after qualifying and before
          the start, never edited, and scored by a separate job after the race (SPEC §9).
        </p>
      </PageHead>
      <section aria-labelledby="scored">
        <h2 id="scored" className="!mt-0">Scored forecasts</h2>
        {s.track_record.length === 0 ? (
          <Empty>No pre-registered forecasts scored yet. Nothing on this page is claimed until a forecast has been registered and scored.</Empty>
        ) : (
          <Table rows={s.track_record} />
        )}
      </section>
      <section aria-labelledby="dry">
        <h2 id="dry">Dry runs</h2>
        <p className="text-sm text-muted">Dry runs replay past races to test the pipeline. They are never counted in the track record.</p>
        <div className="mt-3">{s.dry_runs.length === 0 ? <Empty>No dry runs yet.</Empty> : <Table rows={s.dry_runs} />}</div>
      </section>
      <section aria-labelledby="gallery">
        <h2 id="gallery">Error gallery</h2>
        <p className="text-sm text-muted">
          The backtest races where the remaining-time forecast missed most, with the likely cause found in the data. Backtests, not
          pre-registered forecasts.
        </p>
        {gallery.length === 0 ? (
          <div className="mt-3"><Empty>No error gallery has been exported yet.</Empty></div>
        ) : (
          <ul className="!mt-3 grid gap-4 md:grid-cols-2">
            {gallery.map((g, i) => {
              const c = CAUSE_COLOR[g.cause] ?? "#a4aecb";
              return (
                <li key={`${g.season}-${g.round}`} className="card lift reveal" style={{ animationDelay: `${i * 0.07}s` }}>
                  <div className="absolute inset-y-0 left-0 w-1.5" style={{ background: c }} aria-hidden="true" />
                  <div className="pl-3">
                    <p className="eyebrow !mt-0" style={{ color: c }}>{g.cause}</p>
                    <h3 className="!mt-1 font-display text-xl font-extrabold uppercase italic">{g.event_name}</h3>
                    <p className="!mt-0 text-sm text-muted">Season {g.season}, round {g.round}</p>
                    <p className="mt-2">
                      <span className="stat-num text-4xl">{fmt(g.remaining_time_medae_s)}</span> <span className="text-muted">s median remaining-time error</span>
                    </p>
                    <div className="mt-2 h-2 rounded-full bg-raise" aria-hidden="true">
                      <div className="h-2 rounded-full" style={{ width: `${(g.remaining_time_medae_s / worst) * 100}%`, background: c }} />
                    </div>
                    <p className="mt-2 text-sm">{g.evidence}</p>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </>
  );
}
