import Link from "next/link";
import { Change } from "@/components/Change";
import { PriceMap } from "@/components/PriceMap";
import { TrendChart } from "@/components/TrendChart";
import { monthLabel } from "@/lib/dates";
import { latestMonth, nationalSeries, rowsForMonth } from "@/lib/derive";
import { naira } from "@/lib/format";
import { getStateRows } from "@/lib/queries";
import type { StateRow } from "@/lib/types";

export const revalidate = 86400;

function StateTable({ title, rows }: { title: string; rows: StateRow[] }) {
  return (
    <div className="table-wrap">
      <table>
        <caption>{title}</caption>
        <thead>
          <tr>
            <th>State</th>
            <th className="num">Price per litre</th>
            <th className="num">vs last month</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.code}>
              <td>
                <Link href={`/state/${r.code}`}>{r.name}</Link>
              </td>
              <td className="num">{naira(r.price)}</td>
              <td className="num">
                <Change value={r.momPct} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default async function Home() {
  const all = await getStateRows();
  const month = latestMonth(all);
  if (month === null) {
    return (
      <>
        <h1>Nigeria Petrol Price Watch</h1>
        <p className="lede">No data has been loaded yet.</p>
      </>
    );
  }

  const latest = rowsForMonth(all, month);
  const series = nationalSeries(all);
  const now = series[series.length - 1];
  const dearest = latest.find((r) => r.rankExpensive === 1) ?? latest[0];
  const cheapest = latest.find((r) => r.rankCheapest === 1) ?? latest[0];
  const top5 = latest.filter((r) => r.rankExpensive <= 5).sort((a, b) => a.rankExpensive - b.rankExpensive);
  const bottom5 = latest.filter((r) => r.rankCheapest <= 5).sort((a, b) => a.rankCheapest - b.rankCheapest);

  return (
    <>
      <h1>What does petrol cost in each state?</h1>
      <p className="lede">
        Average retail price of petrol (PMS) for all 36 states and the FCT, from the National
        Bureau of Statistics. Latest report: <strong>{monthLabel(month)}</strong>.
      </p>

      <div className="stats">
        <div className="card">
          <div className="label">National average, {monthLabel(month)}</div>
          <div className="value">{naira(now.price)}</div>
          <div className="sub">
            <Change value={now.momPct} /> vs last month · <Change value={now.yoyPct} /> vs a year ago
          </div>
        </div>
        <div className="card">
          <div className="label">Most expensive state</div>
          <div className="value">{dearest.name}</div>
          <div className="sub">{naira(dearest.price)} per litre</div>
        </div>
        <div className="card">
          <div className="label">Cheapest state</div>
          <div className="value">{cheapest.name}</div>
          <div className="sub">{naira(cheapest.price)} per litre</div>
        </div>
        <div className="card">
          <div className="label">Gap between them</div>
          <div className="value">{naira(dearest.price - cheapest.price)}</div>
          <div className="sub">per litre, same month</div>
        </div>
      </div>

      <h2>Price by state</h2>
      <div className="split">
        <PriceMap rows={latest} />
        <div style={{ display: "grid", gap: 20 }}>
          <StateTable title="Five most expensive" rows={top5} />
          <StateTable title="Five cheapest" rows={bottom5} />
        </div>
      </div>

      <h2>National average over time</h2>
      <TrendChart
        label="Line chart of the national average petrol price by month"
        data={series.map((p) => ({ month: p.month, national: p.price }))}
        lines={[{ key: "national", label: "National average", color: "#b4410f" }]}
      />
      <p className="muted small">
        The national average is the plain mean of the 37 state figures, which matches the number NBS
        publishes. Click any state on the map for its own history.
      </p>
    </>
  );
}
