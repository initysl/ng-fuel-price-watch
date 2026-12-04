"use client";

import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { monthLabel, shortMonthLabel } from "@/lib/dates";
import { nairaShort, naira, pct } from "@/lib/format";

export type ChartPoint = { month: string } & Record<string, number | string | null>;
export type LineSpec = { key: string; label: string; color: string; dashed?: boolean };

type Props = {
  data: ChartPoint[];
  lines: LineSpec[];
  /** How values are written. Strings only: functions can't cross to a client component. */
  format?: "naira" | "rank" | "pct";
  /** Put 1 at the top, for rank charts. */
  reverseY?: boolean;
  height?: number;
  label: string;
};

const FORMATTERS = {
  naira: { axis: (v: number) => nairaShort(v), tip: (v: number) => naira(v) },
  rank: { axis: (v: number) => String(v), tip: (v: number) => `#${v}` },
  pct: { axis: (v: number) => `${v}%`, tip: (v: number) => pct(v) },
};

export function TrendChart({ data, lines, format = "naira", reverseY = false, height = 320, label }: Props) {
  const fmt = FORMATTERS[format];
  return (
    <div className="chart" role="img" aria-label={label}>
      <ResponsiveContainer width="100%" height={height}>
        <LineChart data={data} margin={{ top: 14, right: 16, bottom: 4, left: 4 }}>
          <CartesianGrid stroke="currentColor" strokeOpacity={0.15} vertical={false} />
          <XAxis
            dataKey="month"
            tickFormatter={(v) => shortMonthLabel(String(v))}
            tick={{ fill: "currentColor", fontSize: 12 }}
            stroke="currentColor"
            strokeOpacity={0.3}
            minTickGap={24}
          />
          <YAxis
            reversed={reverseY}
            domain={reverseY ? [1, 37] : ["auto", "auto"]}
            ticks={reverseY ? [1, 10, 20, 30, 37] : undefined}
            interval={reverseY ? 0 : "preserveEnd"}
            tickFormatter={(v) => fmt.axis(Number(v))}
            tick={{ fill: "currentColor", fontSize: 12 }}
            stroke="currentColor"
            strokeOpacity={0.3}
            width={64}
            allowDecimals={false}
          />
          <Tooltip
            formatter={(v) => fmt.tip(Number(v))}
            labelFormatter={(l) => monthLabel(String(l))}
            contentStyle={{ background: "var(--surface)", border: "1px solid var(--line)", borderRadius: 8 }}
            labelStyle={{ color: "var(--text)" }}
            itemStyle={{ color: "var(--text)" }}
          />
          {lines.length > 1 && <Legend wrapperStyle={{ fontSize: 13 }} />}
          {lines.map((l) => (
            <Line
              key={l.key}
              dataKey={l.key}
              name={l.label}
              stroke={l.color}
              strokeWidth={2}
              strokeDasharray={l.dashed ? "5 4" : undefined}
              dot={false}
              connectNulls
              isAnimationActive={false}
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
