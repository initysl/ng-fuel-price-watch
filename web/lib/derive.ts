import { shiftMonth } from "./dates";
import type { StateRow } from "./types";

/** Latest month in a set of rows, or null if there are none. */
export function latestMonth(rows: { month: string }[]): string | null {
  let best: string | null = null;
  for (const r of rows) if (best === null || r.month > best) best = r.month;
  return best;
}

export function rowsForMonth(rows: StateRow[], month: string): StateRow[] {
  return rows.filter((r) => r.month === month);
}

export type NationalPoint = {
  month: string;
  price: number;
  momPct: number | null;
  yoyPct: number | null;
};

/** The national average for every month, with change vs last month and last year. */
export function nationalSeries(rows: StateRow[]): NationalPoint[] {
  const byMonth = new Map<string, number>();
  for (const r of rows) byMonth.set(r.month, r.national);
  const change = (price: number, before: number | undefined) =>
    before === undefined ? null : (price / before - 1) * 100;
  return [...byMonth.keys()].sort().map((month) => {
    const price = byMonth.get(month) as number;
    return {
      month,
      price,
      momPct: change(price, byMonth.get(shiftMonth(month, -1))),
      yoyPct: change(price, byMonth.get(shiftMonth(month, -12))),
    };
  });
}
