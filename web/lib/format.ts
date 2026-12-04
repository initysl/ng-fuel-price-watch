/** Number formatting. Written by hand so the server and the browser always agree. */

const group = (value: number, digits: number) =>
  value.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });

/** "₦1,596.25", or "n/a" for a missing value. */
export function naira(value: number | null | undefined): string {
  if (value == null || Number.isNaN(value)) return "n/a";
  return `₦${group(value, 2)}`;
}

/** "₦1,596", for chart axes. */
export function nairaShort(value: number): string {
  return `₦${group(value, 0)}`;
}

/** "+4.1%" or "−2.0%" (a real minus sign), or "n/a". */
export function pct(value: number | null | undefined, digits = 1): string {
  if (value == null || Number.isNaN(value)) return "n/a";
  const rounded = Number(value.toFixed(digits));
  if (rounded === 0) return `${group(0, digits)}%`;
  return `${rounded > 0 ? "+" : "−"}${group(Math.abs(rounded), digits)}%`;
}

/** "up", "down" or "flat", for styling a change. */
export function direction(value: number | null | undefined): "up" | "down" | "flat" {
  if (value == null || Math.abs(value) < 0.05) return "flat";
  return value > 0 ? "up" : "down";
}
