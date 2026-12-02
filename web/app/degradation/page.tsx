import type { Metadata } from "next";
import DegExplorer from "../../components/DegExplorer";
import { Accent, PageHead, Paper } from "../../components/ui";
import { loadDeg } from "../../lib/data";
import { nameOf } from "../../lib/compound";

export const metadata: Metadata = { title: "Tyre wear" };

export default function Page() {
  const deg = loadDeg();
  const eras = [...new Set(deg.by_era.map((e) => e.era))];
  return (
    <Accent accent="#e58fd8" paper="#8a2f7d">
      <PageHead title="Tyre wear by era and circuit">
        <p className="!mt-0">
          How many seconds a tyre loses per lap as it ages, by compound, for 2022 to 2025 against 2026, and at each circuit
          (SPEC §10.3). Values are shown as exported. Team deviations are not exported yet.
        </p>
      </PageHead>
      <Paper>
        <DegExplorer />
        <h2>Spread by era, as a table</h2>
        <div className="tbl-wrap" tabIndex={0} role="region" aria-label="Wear slope spread by era table">
          <table className="stack">
            <caption className="sr-only">Realized wear slope percentiles by compound and era, in s per lap</caption>
            <thead>
              <tr>
                <th scope="col">Era and compound</th><th scope="col" className="num">Races</th>
                <th scope="col" className="num">10th percentile</th><th scope="col" className="num">Median</th><th scope="col" className="num">90th percentile</th>
              </tr>
            </thead>
            <tbody>
              {eras.flatMap((era) =>
                deg.by_era.filter((e) => e.era === era).map((e) => (
                  <tr key={era + e.compound}>
                    <th scope="row">{e.era}, {nameOf(e.compound)}</th>
                    <td className="num" data-label="Races">{e.n_races}</td>
                    <td className="num" data-label="10th percentile">{e.p10}</td>
                    <td className="num" data-label="Median">{e.p50}</td>
                    <td className="num" data-label="90th percentile">{e.p90}</td>
                  </tr>
                )),
              )}
            </tbody>
          </table>
        </div>
      </Paper>
    </Accent>
  );
}
