import type { Metadata } from "next";
import { Empty } from "../../components/States";
import { Accent, PageHead, Paper } from "../../components/ui";
import { fmt, loadGallery, loadSummary } from "../../lib/data";
import { pct } from "../../lib/scene";

export const metadata: Metadata = { title: "Track record" };

/** Cause chips: fills are dark-text safe on paper and on the dark page. */
const CAUSE_COLOR: Record<string, string> = {
  "safety car": "#f2b91d",
  rain: "#86b9ea",
  "red flag": "#ff4d8d",
  "unusual strategy": "#5ccfb4",
  unexplained: "#aab3c0",
};

function Table({ rows, label }: { rows: Record<string, unknown>[]; label: string }) {
  const cols = [...new Set(rows.flatMap((r) => Object.keys(r)))];
  return (
    <div className="tbl-wrap" tabIndex={0} role="region" aria-label={label}>
      <table className="stack">
        <thead><tr>{cols.map((c) => (<th scope="col" key={c}>{c}</th>))}</tr></thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>{cols.map((c) => (<td key={c} data-label={c}>{typeof r[c] === "object" ? JSON.stringify(r[c]) : String(r[c] ?? "n/a")}</td>))}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function Page() {
  const s = loadSummary();
  const gallery = [...loadGallery()].sort((a, b) => b.remaining_time_medae_s - a.remaining_time_medae_s);
  const worst = Math.max(...gallery.map((g) => g.remaining_time_medae_s), 1);
  const causes = [...new Set(gallery.map((g) => g.cause))];
  return (
    <Accent accent="#a99bf2" paper="#4b3aa6">
      <PageHead title="Track record">
        <p className="!mt-0">
          Every pre-registered forecast against what happened, in date order. A forecast file is written after qualifying and
          before the start, is never edited, and is scored by a separate job after the race (SPEC §9).
        </p>
      </PageHead>
      <Paper>
        <section aria-labelledby="scored">
          <h2 id="scored" className="!mt-0">Scored forecasts</h2>
          {s.track_record.length === 0 ? (
            <Empty>
              <p className="!mt-0 font-semibold text-ink">None yet.</p>
              <p className="!mt-1">
                Nothing here counts until a forecast has been filed before a race and scored after it. Check back after the next race weekend.
              </p>
            </Empty>
          ) : (
            <Table rows={s.track_record} label="Forecast table" />
          )}
        </section>

        <section aria-labelledby="dry" className="mt-12">
          <h2 id="dry">Dry runs</h2>
          <p className="fine !mt-0">Dry runs replay past races to test the pipeline. They are never counted in the track record.</p>
          <div className="mt-3">{s.dry_runs.length === 0 ? <Empty>No dry runs yet.</Empty> : <Table rows={s.dry_runs} label="Dry run table" />}</div>
        </section>

        <section aria-labelledby="gallery" className="mt-12">
          <h2 id="gallery">Where the forecast missed most</h2>
          <p className="fine !mt-0 max-w-[62ch]">
            These backtest races had the largest median remaining-time error, each with the likely cause found in the data.
            They are backtests, not pre-registered forecasts. A longer bar is a bigger miss.
          </p>
          {gallery.length === 0 ? (
            <div className="mt-3"><Empty>No error gallery has been exported yet. Run the site export to create it.</Empty></div>
          ) : (
            <>
              <ul className="!mt-3 flex flex-wrap gap-2" aria-label="Causes">
                {causes.map((c) => (
                  <li key={c}><span className="tag" style={{ background: CAUSE_COLOR[c] ?? "#aab3c0" }}>{c}</span></li>
                ))}
              </ul>
              <ol className="!mt-4">
                {gallery.map((g) => {
                  const c = CAUSE_COLOR[g.cause] ?? "#aab3c0";
                  return (
                    <li key={`${g.season}-${g.round}`} className="grid gap-x-8 gap-y-2 border-t border-line py-4 !max-w-none lg:grid-cols-[15rem_1fr_1.1fr]">
                      <div>
                        <h3 className="!mt-0 !text-2xl">{g.event_name}</h3>
                        <p className="fine !mt-0.5">Season {g.season}, round {g.round}</p>
                      </div>
                      <div>
                        <div className="hbar !h-5" role="img" aria-label={`Median remaining-time error ${g.remaining_time_medae_s} seconds`}>
                          <span style={{ width: `${pct(g.remaining_time_medae_s, worst)}%`, background: c, boxShadow: "inset 0 0 0 1px rgba(16,20,27,0.35)" }} />
                        </div>
                        <p className="!mt-1 text-sm"><span className="tnum font-semibold">{fmt(g.remaining_time_medae_s)} s</span> <span className="text-muted">median remaining-time error</span></p>
                      </div>
                      <div>
                        <p className="!mt-0"><span className="tag" style={{ background: c }}>{g.cause}</span></p>
                        <p className="fine !mt-1">{g.evidence}</p>
                      </div>
                    </li>
                  );
                })}
              </ol>
            </>
          )}
        </section>
      </Paper>
    </Accent>
  );
}
