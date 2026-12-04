import { toCsv } from "@/lib/csv";
import { latestMonth } from "@/lib/derive";
import { getStateRows } from "@/lib/queries";

// Built once and refreshed daily, like the pages.
export const dynamic = "force-static";
export const revalidate = 86400;

const round = (value: number | null, digits = 2) =>
  value === null ? null : Number(value.toFixed(digits));

export async function GET() {
  const rows = await getStateRows();
  const latest = latestMonth(rows);
  if (latest === null) return new Response("No data has been loaded yet.\n", { status: 503 });

  const notes = [
    "# Nigeria Petrol Price Watch: average retail price of petrol (PMS) by state and month, NGN per litre.",
    "# Source: National Bureau of Statistics (NBS), Premium Motor Spirit (Petrol) Price Watch. Cleaned and combined by this project; not endorsed by the NBS.",
    `# Latest report month: ${latest.slice(0, 7)}. File generated: ${new Date().toISOString().slice(0, 10)}.`,
    "# Prices and percentages are rounded to 2 decimals. rank_expensive 1 is the most expensive state that month.",
    "# Lines starting with # are notes. pandas: read_csv(url, comment='#'). R: read.csv(url, comment.char='#').",
  ].join("\n");

  const csv = toCsv(
    [
      "product_code",
      "state_code",
      "state_name",
      "zone",
      "price_month",
      "avg_price_ngn",
      "national_avg_ngn",
      "vs_national_pct",
      "mom_pct",
      "yoy_pct",
      "rank_expensive",
      "rank_cheapest",
    ],
    rows.map((r) => [
      "PMS",
      r.code,
      r.name,
      r.zone,
      r.month,
      round(r.price),
      round(r.national),
      round(r.vsNationalPct),
      round(r.momPct),
      round(r.yoyPct),
      r.rankExpensive,
      r.rankCheapest,
    ]),
  );

  return new Response(`${notes}\n${csv}`, {
    headers: {
      "Content-Type": "text/csv; charset=utf-8",
      "Content-Disposition": `attachment; filename="ng-petrol-prices-by-state-${latest.slice(0, 7)}.csv"`,
    },
  });
}
