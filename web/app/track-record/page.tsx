import type { Metadata } from "next";
import { Empty } from "../../components/States";
import { loadSummary } from "../../lib/data";

export const metadata: Metadata = { title: "Track record" };

function Table({ rows }: { rows: Record<string, unknown>[] }) {
  const cols = [...new Set(rows.flatMap((r) => Object.keys(r)))];
  return (
    <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Forecast table">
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
  return (
    <>
      <h1>Track record</h1>
      <p className="text-muted">
        Every pre-registered forecast against reality, in date order. A forecast file is written after qualifying and before
        the start, never edited, and scored by a separate job after the race (SPEC §9).
      </p>
      <h2>Scored forecasts</h2>
      {s.track_record.length === 0 ? (
        <Empty>No pre-registered forecasts scored yet. Nothing on this page is claimed until a forecast has been registered and scored.</Empty>
      ) : (
        <Table rows={s.track_record} />
      )}
      <h2>Dry runs</h2>
      <p className="text-sm text-muted">Dry runs replay past races to test the pipeline. They are never counted in the track record.</p>
      {s.dry_runs.length === 0 ? <Empty>No dry runs yet.</Empty> : <Table rows={s.dry_runs} />}
    </>
  );
}
