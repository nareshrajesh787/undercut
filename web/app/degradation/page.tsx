import type { Metadata } from "next";
import DegExplorer from "../../components/DegExplorer";
import { Accent, PageHead } from "../../components/ui";
import { loadDeg } from "../../lib/data";

export const metadata: Metadata = { title: "Degradation explorer" };

export default function Page() {
  const deg = loadDeg();
  const eras = [...new Set(deg.by_era.map((e) => e.era))];
  return (
    <Accent accent="#e58fd8">
      <PageHead title="Tyre wear by era and circuit">
        <p className="!mt-0">
          Realized wear slopes (seconds per lap gained per lap of tyre age) by compound, for 2022 to 2025 against 2026,
          and by circuit (SPEC §10.3). Values are shown as exported. Team deviations are not exported yet.
        </p>
      </PageHead>
      <DegExplorer />
      <h2>Spread by era (table)</h2>
      <div className="tbl-wrap" tabIndex={0} role="region" aria-label="Wear slope spread by era table">
        <table>
          <caption className="sr-only">Realized wear slope percentiles by compound and era, in s per lap</caption>
          <thead>
            <tr>
              <th scope="col">Era</th><th scope="col">Compound</th><th scope="col" className="num">Races</th>
              <th scope="col" className="num">p10</th><th scope="col" className="num">p50</th><th scope="col" className="num">p90</th>
            </tr>
          </thead>
          <tbody>
            {eras.flatMap((era) =>
              deg.by_era.filter((e) => e.era === era).map((e) => (
                <tr key={era + e.compound}>
                  <td>{e.era}</td><td>{e.compound}</td><td className="num">{e.n_races}</td>
                  <td className="num">{e.p10}</td><td className="num">{e.p50}</td><td className="num">{e.p90}</td>
                </tr>
              )),
            )}
          </tbody>
        </table>
      </div>
    </Accent>
  );
}
