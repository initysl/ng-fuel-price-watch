import { describe, expect, it } from "vitest";
import { escapeCsv, toCsv } from "../lib/csv";
import { monthLabel, monthsBetween, shiftMonth, shortMonthLabel } from "../lib/dates";
import { latestMonth, nationalSeries } from "../lib/derive";
import { direction, naira, nairaShort, pct } from "../lib/format";
import { legendGradient, position, priceColor } from "../lib/scale";
import type { StateRow } from "../lib/types";

describe("dates", () => {
  it("shifts months across year ends, both ways", () => {
    expect(shiftMonth("2026-05-01", 1)).toBe("2026-06-01");
    expect(shiftMonth("2026-12-01", 1)).toBe("2027-01-01");
    expect(shiftMonth("2026-01-01", -1)).toBe("2025-12-01");
    expect(shiftMonth("2026-05-01", -12)).toBe("2025-05-01");
    expect(shiftMonth("2026-05-17", 0)).toBe("2026-05-01");
  });

  it("counts whole months between two dates", () => {
    expect(monthsBetween("2026-05-01", "2026-11-22")).toBe(6);
    expect(monthsBetween("2026-05-01", "2026-05-31")).toBe(0);
    expect(monthsBetween("2026-05-01", "2025-05-01")).toBe(-12);
  });

  it("labels months without a timezone shift", () => {
    expect(monthLabel("2026-05-01")).toBe("May 2026");
    expect(monthLabel("2026-01-01")).toBe("Jan 2026");
    expect(shortMonthLabel("2025-12-01")).toBe("Dec 25");
  });

  it("rejects things that are not dates", () => {
    expect(() => shiftMonth("May 2026", 1)).toThrow();
    expect(() => shiftMonth("2026-13-01", 1)).toThrow();
  });
});

describe("format", () => {
  it("writes naira with a sign and two decimals", () => {
    expect(naira(1596.25)).toBe("₦1,596.25");
    expect(naira(966.6)).toBe("₦966.60");
    expect(naira(1234567.891)).toBe("₦1,234,567.89");
  });

  it("copes with missing values", () => {
    expect(naira(null)).toBe("n/a");
    expect(naira(undefined)).toBe("n/a");
    expect(pct(null)).toBe("n/a");
    expect(pct(Number.NaN)).toBe("n/a");
  });

  it("writes axis labels without decimals", () => {
    expect(nairaShort(1596.25)).toBe("₦1,596");
  });

  it("writes percentages with an explicit sign and a real minus", () => {
    expect(pct(4.13)).toBe("+4.1%");
    expect(pct(-2)).toBe("−2.0%");
    expect(pct(0)).toBe("0.0%");
    expect(pct(0.04)).toBe("0.0%"); // rounds to zero: no sign
    expect(pct(22.55, 2)).toBe("+22.55%");
  });

  it("classes a change as up, down or flat", () => {
    expect(direction(3)).toBe("up");
    expect(direction(-3)).toBe("down");
    expect(direction(0.01)).toBe("flat");
    expect(direction(null)).toBe("flat");
  });
});

describe("colour scale", () => {
  it("places a value between min and max, clamped", () => {
    expect(position(1000, 1000, 2000)).toBe(0);
    expect(position(1500, 1000, 2000)).toBe(0.5);
    expect(position(2500, 1000, 2000)).toBe(1);
    expect(position(500, 1000, 2000)).toBe(0);
  });

  it("does not divide by zero when every price is equal", () => {
    expect(position(1200, 1200, 1200)).toBe(0.5);
  });

  it("goes from light to dark", () => {
    expect(priceColor(0)).toBe("hsl(48.0 90.0% 92.0%)");
    expect(priceColor(1)).toBe("hsl(8.0 75.0% 32.0%)");
    expect(priceColor(-5)).toBe(priceColor(0));
    expect(priceColor(9)).toBe(priceColor(1));
  });

  it("builds a gradient with the requested number of stops", () => {
    expect(legendGradient(3).match(/hsl\(/g)).toHaveLength(3);
  });
});

describe("csv", () => {
  it("quotes only what needs it", () => {
    expect(escapeCsv("Lagos")).toBe("Lagos");
    expect(escapeCsv("a,b")).toBe('"a,b"');
    expect(escapeCsv('say "hi"')).toBe('"say ""hi"""');
    expect(escapeCsv("two\nlines")).toBe('"two\nlines"');
    expect(escapeCsv(" padded")).toBe('" padded"');
  });

  it("writes nulls as empty cells and numbers as numbers", () => {
    expect(toCsv(["a", "b"], [[1.5, null], ["x", 2]])).toBe("a,b\n1.5,\nx,2\n");
  });
});

function row(code: string, month: string, national: number): StateRow {
  return {
    code, name: code, zone: "Z", month, price: national, national,
    vsNationalPct: 0, momPct: null, yoyPct: null, rankExpensive: 1, rankCheapest: 1,
  };
}

describe("derive", () => {
  it("finds the latest month", () => {
    expect(latestMonth([])).toBeNull();
    expect(latestMonth([{ month: "2026-03-01" }, { month: "2026-05-01" }, { month: "2026-04-01" }])).toBe("2026-05-01");
  });

  it("works out change vs last month and last year from the right months", () => {
    const rows = [
      row("A", "2025-05-01", 800),
      row("A", "2026-04-01", 1000),
      row("A", "2026-05-01", 1100),
      row("B", "2026-05-01", 1100), // two states, one national figure per month
    ];

    const series = nationalSeries(rows);
    const may = series[series.length - 1];

    expect(series.map((p) => p.month)).toEqual(["2025-05-01", "2026-04-01", "2026-05-01"]);
    expect(may.momPct).toBeCloseTo(10);
    expect(may.yoyPct).toBeCloseTo(37.5);
    expect(series[1].momPct).toBeNull(); // March 2026 is missing
  });

  it("gives null, not a wrong comparison, when a month is missing", () => {
    const series = nationalSeries([row("A", "2025-05-01", 800), row("A", "2026-05-01", 1100)]);

    expect(series[1].momPct).toBeNull();
    expect(series[1].yoyPct).toBeCloseTo(37.5);
  });
});
