"use client";

import { useEffect, useState } from "react";
import {
  CartesianGrid,
  type DotItemDotProps,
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

function usePrefersReducedMotion() {
  // Render static on the server and during hydration. Enable motion only after
  // the browser preference is known, so reduced-motion users never see a flash.
  const [prefersReducedMotion, setPrefersReducedMotion] = useState(true);

  useEffect(() => {
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => setPrefersReducedMotion(media.matches);
    update();
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);

  return prefersReducedMotion;
}

function LatestDataPoint({
  cx,
  cy,
  index,
  points,
  color,
}: DotItemDotProps & { color: string }) {
  if (index !== points.length - 1 || typeof cx !== "number" || typeof cy !== "number") {
    return null;
  }

  return (
    <g className="chart-latest-point" aria-hidden="true">
      <circle className="chart-latest-halo" cx={cx} cy={cy} r={9} fill={color} />
      <circle cx={cx} cy={cy} r={3.5} fill="var(--surface)" stroke={color} strokeWidth={2} />
    </g>
  );
}

export function TrendChart({ data, lines, format = "naira", reverseY = false, height = 320, label }: Props) {
  const fmt = FORMATTERS[format];
  const prefersReducedMotion = usePrefersReducedMotion();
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
            cursor={{ stroke: "var(--muted-foreground)", strokeDasharray: "4 4", strokeOpacity: 0.55 }}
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
              dot={(dotProps) => <LatestDataPoint {...dotProps} color={l.color} />}
              activeDot={{ r: 4, strokeWidth: 2 }}
              connectNulls
              isAnimationActive={!prefersReducedMotion}
              animationDuration={850}
              animationEasing="ease-out"
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
