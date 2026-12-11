import type { Metadata } from "next";
import { Change } from "@/components/Change";
import { TrendChart } from "@/components/TrendChart";
import { monthLabel } from "@/lib/dates";
import { latestMonth } from "@/lib/derive";
import { naira } from "@/lib/format";
import { getZoneRows } from "@/lib/queries";
import { productCode, productFuelName } from "@/lib/products";

export const revalidate = 86400;
export async function generateMetadata({ searchParams }: { searchParams: Promise<{ product?: string }> }): Promise<Metadata> {
  const fuel = productFuelName(productCode((await searchParams).product));
  return { title: `${fuel[0].toUpperCase() + fuel.slice(1)} prices by zone` };
}

const COLORS = [
  "var(--series-one)",
  "var(--series-two)",
  "var(--series-three)",
  "var(--series-four)",
  "var(--series-five)",
  "var(--series-six)",
];

export default async function Zones({ searchParams }: { searchParams: Promise<{ product?: string }> }) {
  const product = productCode((await searchParams).product);
  const fuel = productFuelName(product);
  const rows = await getZoneRows(product);
  const month = latestMonth(rows);
  if (month === null) return <p className="lede">No data has been loaded yet.</p>;

  const zones = [...new Set(rows.map((r) => r.zone))];
  const byMonth = new Map<string, Record<string, number | string>>();
  for (const r of rows) {
    const point = byMonth.get(r.month) ?? { month: r.month };
    point[r.zone] = r.price;
    byMonth.set(r.month, point);
  }
  const data = [...byMonth.values()].sort((a, b) => String(a.month).localeCompare(String(b.month)));
  const latest = rows.filter((r) => r.month === month).sort((a, b) => b.price - a.price);

  return (
    <>
      <h1>{fuel[0].toUpperCase() + fuel.slice(1)} prices by zone</h1>
      <p className="lede">
        Average {fuel} price across the states in each of Nigeria&apos;s six geopolitical zones, for every month. We
        compute these from the state figures, so the whole history is on one footing.
      </p>

      <TrendChart
        label={`Line chart of the average ${fuel} price in each of the six zones`}
        data={data as never}
        lines={zones.map((z, i) => ({ key: z, label: z, color: COLORS[i % COLORS.length] }))}
        height={380}
      />

      <h2>{monthLabel(month)}</h2>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Zone</th>
              <th className="num">Average per litre</th>
              <th className="num">vs last month</th>
              <th className="num">States</th>
            </tr>
          </thead>
          <tbody>
            {latest.map((z) => (
              <tr key={z.zone}>
                <td>{z.zone}</td>
                <td className="num">{naira(z.price)}</td>
                <td className="num">
                  <Change value={z.momPct} />
                </td>
                <td className="num">{z.nStates}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
