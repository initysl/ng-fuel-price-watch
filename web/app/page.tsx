import Link from "next/link";
import { Change } from "@/components/Change";
import { PriceMap } from "@/components/PriceMap";
import { TrendChart } from "@/components/TrendChart";
import { monthLabel } from "@/lib/dates";
import { latestMonth, nationalSeries, rowsForMonth } from "@/lib/derive";
import { naira } from "@/lib/format";
import { getStateRows } from "@/lib/queries";
import type { StateRow } from "@/lib/types";
import { productCode, productFuelName, type ProductCode } from "@/lib/products";

export const revalidate = 86400;

function RankGroup({ title, hint, rows, product }: { title: string; hint: string; rows: StateRow[]; product: ProductCode }) {
  return (
    <section className="rank-group" aria-label={title}>
      <div className="rank-heading">
        <h3>{title}</h3>
        <span>{hint}</span>
      </div>
      <ol className="rank-list">
        {rows.map((row, index) => (
          <li className="rank-row" key={row.code}>
            <span className="rank-number">{String(index + 1).padStart(2, "0")}</span>
            <Link className="rank-name" href={`/state/${row.code}${product === "PMS" ? "" : `?product=${product}`}`}>
              {row.name}
            </Link>
            <span className="rank-price">
              {naira(row.price)} <Change value={row.momPct} />
            </span>
          </li>
        ))}
      </ol>
    </section>
  );
}

function Metric({ label, value, note, icon }: {
  label: string;
  value: React.ReactNode;
  note: React.ReactNode;
  icon: string;
}) {
  return (
    <article className="metric-card">
      <div className="metric-label">
        <span>{label}</span>
        <span className="metric-icon" aria-hidden="true">
          {icon}
        </span>
      </div>
      <div className="metric-value">{value}</div>
      <div className="metric-note">{note}</div>
    </article>
  );
}

export default async function Home({ searchParams }: { searchParams: Promise<{ product?: string }> }) {
  const product = productCode((await searchParams).product);
  const fuel = productFuelName(product);
  const all = await getStateRows(product);
  const month = latestMonth(all);
  if (month === null) {
    return (
      <section className="page-head">
        <p className="eyebrow">Nigeria · {product} market monitor</p>
        <h1>{fuel[0].toUpperCase() + fuel.slice(1)} prices, <em>in focus.</em></h1>
        <p className="lede">
          No data has been loaded yet. Once the first NBS release is added, this space will map
          prices across all 36 states and the FCT.
        </p>
      </section>
    );
  }

  const latest = rowsForMonth(all, month);
  const series = nationalSeries(all);
  const now = series[series.length - 1];
  const dearest = latest.find((row) => row.rankExpensive === 1) ?? latest[0];
  const cheapest = latest.find((row) => row.rankCheapest === 1) ?? latest[latest.length - 1];
  const top5 = latest
    .filter((row) => row.rankExpensive <= 5)
    .sort((a, b) => a.rankExpensive - b.rankExpensive);
  const bottom5 = latest
    .filter((row) => row.rankCheapest <= 5)
    .sort((a, b) => a.rankCheapest - b.rankCheapest);

  return (
    <>
      <section className="page-head">
        <p className="eyebrow">Nigeria · {product} market monitor</p>
        <h1>{fuel[0].toUpperCase() + fuel.slice(1)} prices, <em>in focus.</em></h1>
        <p className="lede">
          A clearer view of what Nigerians pay across the country. Explore state averages, compare
          regions, and follow the monthly signal in NBS data.
        </p>
      </section>

      <section
        className="metric-grid"
        aria-label={`Key ${fuel} price indicators for ${monthLabel(month)}`}
      >
        <Metric
          label="National average"
          value={naira(now.price)}
          note={<>per litre · <strong>{monthLabel(month)}</strong></>}
          icon="◎"
        />
        <Metric
          label="Monthly movement"
          value={now.momPct == null ? "—" : <Change value={now.momPct} />}
          note={<>versus the previous report</>}
          icon="↗"
        />
        <Metric
          label="Highest state average"
          value={naira(dearest.price)}
          note={
            <>
              <strong>{dearest.name}</strong> · per litre
            </>
          }
          icon="▲"
        />
        <Metric
          label="State price spread"
          value={naira(dearest.price - cheapest.price)}
          note={<>highest to lowest · per litre</>}
          icon="↔"
        />
      </section>

      <section className="dashboard-grid" aria-label="State price map and rankings">
        <div className="panel map-panel">
          <div className="panel-heading">
            <div>
              <p className="section-kicker">Geographic view</p>
              <h2>Prices across Nigeria</h2>
              <p>Scrub the signal. See how prices move across states.</p>
            </div>
          </div>
          <PriceMap
            product={product}
            rows={all.map(({ code, name, month, price, national, momPct }) => ({
              code,
              name,
              month,
              price,
              national,
              momPct,
            }))}
          />
        </div>

        <aside className="panel rank-panel" aria-label="State price rankings">
          <div className="panel-heading">
            <div>
              <p className="section-kicker">State rankings</p>
              <h2>Price extremes</h2>
              <p>Average naira per litre, with monthly change.</p>
            </div>
            <span className="panel-tag">Latest · {monthLabel(month)}</span>
          </div>
          <RankGroup title="Highest averages" hint="most expensive" rows={top5} product={product} />
          <RankGroup title="Lowest averages" hint="most affordable" rows={bottom5} product={product} />
        </aside>
      </section>

      <section aria-labelledby="trend-title">
        <div className="section-row">
          <div>
            <p className="section-kicker">Long view</p>
            <h2 id="trend-title">The national price signal</h2>
            <p>Monthly average across all 36 states and the FCT.</p>
          </div>
          <Link className="text-link" href={`/spread${product === "PMS" ? "" : `?product=${product}`}`}>
            Explore price spread
          </Link>
        </div>
        <div className="trend-panel">
          <TrendChart
            label={`Line chart of the national average ${fuel} price by month`}
            data={series.map((point) => ({ month: point.month, national: point.price }))}
            lines={[{ key: "national", label: "National average", color: "var(--series-one)" }]}
          />
        </div>
        <p className="muted small" style={{ marginTop: 12 }}>
          Source: National Bureau of Statistics, Nigeria. These are monthly state averages, not live
          pump prices.
        </p>
      </section>
    </>
  );
}
