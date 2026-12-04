/** Month arithmetic on 'YYYY-MM-DD' strings. No Date objects, so no timezone surprises. */

const SHORT = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export function parseMonth(iso: string): { year: number; month: number } {
  const match = /^(\d{4})-(\d{2})-\d{2}$/.exec(iso);
  if (!match) throw new Error(`Not a YYYY-MM-DD date: ${iso}`);
  const month = Number(match[2]);
  if (month < 1 || month > 12) throw new Error(`Not a valid month: ${iso}`);
  return { year: Number(match[1]), month };
}

/** First day of the month n months after iso (n may be negative). */
export function shiftMonth(iso: string, n: number): string {
  const { year, month } = parseMonth(iso);
  const total = year * 12 + (month - 1) + n;
  const y = Math.floor(total / 12);
  const m = (((total % 12) + 12) % 12) + 1;
  return `${y}-${String(m).padStart(2, "0")}-01`;
}

/** Whole months from a to b (positive when b is later). */
export function monthsBetween(a: string, b: string): number {
  const x = parseMonth(a);
  const y = parseMonth(b);
  return (y.year - x.year) * 12 + (y.month - x.month);
}

/** "May 2026" */
export function monthLabel(iso: string): string {
  const { year, month } = parseMonth(iso);
  return `${SHORT[month - 1]} ${year}`;
}

/** "May 26", for chart axes */
export function shortMonthLabel(iso: string): string {
  const { year, month } = parseMonth(iso);
  return `${SHORT[month - 1]} ${String(year).slice(2)}`;
}
