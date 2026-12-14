import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Change } from "@/components/Change";
import { TrendChart } from "@/components/TrendChart";
import { monthLabel } from "@/lib/dates";
import { latestMonth } from "@/lib/derive";
import { naira } from "@/lib/format";
import { getStateRows, getZoneRows } from "@/lib/queries";
import { productCode, productFuelName } from "@/lib/products";

export const revalidate = 86400;
export const dynamicParams = false; // only the states that exist; anything else is a 404

type Params = { params: Promise<{ code: string }>; searchParams: Promise<{ product?: string }> };

export async function generateStaticParams() {
  const rows = await getStateRows();
  return [...new Set(rows.map((r) => r.code))].map((code) => ({ code }));
}

export async function generateMetadata({ params, searchParams }: Params): Promise<Metadata> {
  const { code } = await params;
  const product = productCode((await searchParams).product);
  const name = (await getStateRows(product)).find((r) => r.code === code)?.name;
  return { title: name ? `${productFuelName(product)} price in ${name}` : "State not found" };
}

export default async function StatePage({ params, searchParams }: Params) {
  const { code } = await params;
  const product = productCode((await searchParams).product);
  const fuel = productFuelName(product);
  const all = await getStateRows(product);
  const history = all.filter((r) => r.code === code); // already in month order
  if (history.length === 0) notFound();

  const now = history[history.length - 1];
  const zones = (await getZoneRows(product)).filter((z) => z.zone === now.zone);
  const zoneByMonth = new Map(zones.map((z) => [z.month, z.price]));
  const month = latestMonth(all) ?? now.month;

  const priceData = history.map((r) => ({
    month: r.month,
    state: r.price,
    zone: zoneByMonth.get(r.month) ?? null,
    national: r.national,
  }));
  const rankData = history.map((r) => ({ month: r.month, rank: r.rankExpensive }));
  const recent = [...history].reverse().slice(0, 12);

  return (
    <>
      <p className="muted small">
        <Link href={`/${product === "PMS" ? "" : `?product=${product}`}`}>Overview</Link> / {now.zone}
      </p>
      <h1>{fuel[0].toUpperCase() + fuel.slice(1)} price in {now.name}</h1>
      <p className="lede">
        {monthLabel(now.month)}
        {now.month !== month && ` (the last month with data for this state; the latest report is ${monthLabel(month)})`}
      </p>

      <div className="stats">
        <div className="card">
          <div className="label">Average price</div>
          <div className="value">{naira(now.price)}</div>
          <div className="sub">
            <Change value={now.momPct} /> vs last month · <Change value={now.yoyPct} /> vs a year ago
          </div>
        </div>
        <div className="card">
          <div className="label">Rank (1 = most expensive)</div>
          <div className="value">
            #{now.rankExpensive} <span className="muted small">of 37</span>
          </div>
          <div className="sub">{now.rankCheapest === 1 ? "The cheapest state" : `#${now.rankCheapest} cheapest`}</div>
        </div>
        <div className="card">
          <div className="label">Against the national average</div>
          <div className="value">
            <Change value={now.vsNationalPct} />
          </div>
          <div className="sub">national average {naira(now.national)}</div>
        </div>
      </div>

      <h2>Price over time</h2>
      <TrendChart
        label={`Line chart of ${fuel} price in ${now.name}, its zone and the national average`}
        data={priceData}
        lines={[
          { key: "state", label: now.name, color: "var(--series-one)" },
          { key: "zone", label: `${now.zone} average`, color: "var(--series-two)", dashed: true },
          { key: "national", label: "National average", color: "var(--series-muted)", dashed: true },
        ]}
      />

      <h2>Rank over time</h2>
      <TrendChart
        label={`Line chart of ${now.name}'s rank among the 37 states, 1 being the most expensive`}
        data={rankData}
        lines={[{ key: "rank", label: "Rank", color: "var(--series-one)" }]}
        format="rank"
        reverseY
        height={240}
      />

      <h2>Last 12 months</h2>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Month</th>
              <th className="num">Price per litre</th>
              <th className="num">vs last month</th>
              <th className="num">Rank</th>
            </tr>
          </thead>
          <tbody>
            {recent.map((r) => (
              <tr key={r.month}>
                <td>{monthLabel(r.month)}</td>
                <td className="num">{naira(r.price)}</td>
                <td className="num">
                  <Change value={r.momPct} />
                </td>
                <td className="num">#{r.rankExpensive}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
