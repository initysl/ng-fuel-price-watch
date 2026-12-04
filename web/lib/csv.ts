/** Minimal CSV writer (RFC 4180 quoting). */

export type Cell = string | number | null | undefined;

export function escapeCsv(value: Cell): string {
  if (value == null) return "";
  const text = String(value);
  return /[",\r\n]|^\s|\s$/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
}

export function toCsv(columns: string[], rows: Cell[][]): string {
  const lines = [columns.map(escapeCsv).join(","), ...rows.map((r) => r.map(escapeCsv).join(","))];
  return lines.join("\n") + "\n";
}
