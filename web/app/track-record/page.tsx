import type { Metadata } from "next";
import { Empty } from "../../components/States";
import { Accent, PageHead } from "../../components/ui";
import { fmt, loadGallery, loadSummary } from "../../lib/data";

export const metadata: Metadata = { title: "Track record" };

const CAUSE_COLOR: Record<string, string> = {
  "safety car": "#F2B91D",
  rain: "#86b9ea",
  "red flag": "#ff4d8d",
  "unusual strategy": "#5ccfb4",
  unexplained: "#A6A59D",
};

function Table({ rows }: { rows: Record<string, unknown>[] }) {
  const cols = [...new Set(rows.flatMap((r) => Object.keys(r)))];
  return (
    <div className="tbl-wrap" tabIndex={0} role="region" aria-label="Forecast table">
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
    <Accent accent="#a99bf2">
      <PageHead title="Track record">
        <p className="!mt-0">
          Every pre-registered forecast against what happened, in date order. A forecast file is written after qualifying and
          before the start, is never edited, and is scored by a separate job after the race (SPEC §9).
        </p>
      </PageHead>
      <section aria-labelledby="scored" className="sec">
        <h2 id="scored">Scored forecasts</h2>
        {s.track_record.length === 0 ? (
          <Empty>No pre-registered forecasts are scored yet. Nothing here counts until a forecast has been filed before a race and scored after it. Check back after the next race weekend.</Empty>
        ) : (
          <Table rows={s.track_record} />
        )}
      </section>
      <section aria-labelledby="dry" className="sec">
        <h2 id="dry">Dry runs</h2>
        <p className="!mt-0 text-muted">Dry runs replay past races to test the pipeline. They are never counted in the track record.</p>
        <div className="mt-3">{s.dry_runs.length === 0 ? <Empty>No dry runs yet.</Empty> : <Table rows={s.dry_runs} />}</div>
      </section>
      <section aria-labelledby="gallery" className="sec wide">
        <h2 id="gallery">Where the forecast missed most</h2>
        <p className="!mt-0 text-muted">
          These backtest races had the largest remaining-time error, each with the likely cause found in the data. They are
          backtests, not pre-registered forecasts.
        </p>
        {gallery.length === 0 ? (
          <div className="mt-3"><Empty>No error gallery has been exported yet. Run the site export to create it.</Empty></div>
        ) : (
          <ul className="!mt-4">
            {gallery.map((g) => {
              const c = CAUSE_COLOR[g.cause] ?? "#A6A59D";
              return (
                <li key={`${g.season}-${g.round}`} className="grid gap-x-8 gap-y-1 border-t border-line py-5 !max-w-none lg:grid-cols-12">
                  <div className="lg:col-span-4">
                    <h3 className="!mt-0 text-3xl">{g.event_name}</h3>
                    <p className="!mt-1 text-sm text-muted">Season {g.season}, round {g.round}</p>
                  </div>
                  <div className="lg:col-span-3">
                    <p className="!mt-0">
                      <span className="stat-num text-5xl">{fmt(g.remaining_time_medae_s)}</span> <span className="text-muted">s</span>
                    </p>
                    <p className="label !mt-1">median remaining-time error</p>
                    <div className="mt-2 h-1.5 bg-raise" aria-hidden="true">
                      <div className="h-1.5" style={{ width: `${(g.remaining_time_medae_s / worst) * 100}%`, background: c }} />
                    </div>
                  </div>
                  <div className="lg:col-span-5">
                    <p className="!mt-0 font-semibold" style={{ color: c }}>{g.cause}</p>
                    <p className="!mt-1 text-muted">{g.evidence}</p>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </Accent>
  );
}
