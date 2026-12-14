"use client";

import type { FeatureCollection, Geometry } from "geojson";
import { geoMercator, geoPath } from "d3-geo";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { FiPause, FiPlay } from "react-icons/fi";
import states from "@/data/ng-states.json";
import { monthLabel } from "@/lib/dates";
import { naira } from "@/lib/format";
import { productFuelName, type ProductCode } from "@/lib/products";
import { legendGradient, position, priceColor } from "@/lib/scale";
import type { StateRow } from "@/lib/types";

const shapes = states as unknown as FeatureCollection<Geometry, { code: string; name: string }>;
const WIDTH = 640;
const HEIGHT = 560;
const PLAY_INTERVAL_MS = 850;
const CHANGE_EPSILON = 0.05;

type MapMode = "price" | "movement";
type PulseRow = Pick<StateRow, "code" | "name" | "month" | "price" | "national" | "momPct">;

function signedPercent(value: number): string {
  return `${value > 0 ? "+" : ""}${value.toFixed(1)}%`;
}

function movementColor(value: number | null, limit: number): string {
  if (value === null || Math.abs(value) < CHANGE_EPSILON) return "var(--nodata)";
  const strength = Math.min(1, Math.abs(value) / limit);
  const tint = Math.round(100 - strength * 78);
  return `color-mix(in srgb, var(--nodata) ${tint}%, ${value > 0 ? "var(--up)" : "var(--down)"})`;
}

export function PriceMap({ rows, product = "PMS" }: { rows: PulseRow[]; product?: ProductCode }) {
  const productQuery = product === "PMS" ? "" : `?product=${product}`;
  const fuel = productFuelName(product);
  const months = useMemo(() => [...new Set(rows.map((row) => row.month))].sort(), [rows]);
  const series = useMemo(() => {
    const nationalByMonth = new Map<string, number>();
    for (const row of rows) nationalByMonth.set(row.month, row.national);
    return months.map((month) => ({ month, price: nationalByMonth.get(month) ?? 0 }));
  }, [months, rows]);
  const [selectedIndex, setSelectedIndex] = useState(Math.max(0, months.length - 1));
  const [mode, setMode] = useState<MapMode>("movement");
  const [playing, setPlaying] = useState(false);

  useEffect(() => {
    setSelectedIndex(Math.max(0, months.length - 1));
  }, [months.length]);

  useEffect(() => {
    if (!playing) return;
    const timer = window.setTimeout(() => {
      if (selectedIndex >= months.length - 1) {
        setPlaying(false);
        return;
      }
      setSelectedIndex((index) => index + 1);
    }, PLAY_INTERVAL_MS);
    return () => window.clearTimeout(timer);
  }, [months.length, playing, selectedIndex]);

  const selectedMonth = months[selectedIndex] ?? months[months.length - 1];
  const selectedRows = rows.filter((row) => row.month === selectedMonth);
  const prices = selectedRows.map((row) => row.price);
  const changes = selectedRows.map((row) => Math.abs(row.momPct ?? 0));
  const minPrice = Math.min(...prices);
  const maxPrice = Math.max(...prices);
  const maxMovement = Math.max(1, ...changes);
  const largestIncrease = selectedRows.reduce<PulseRow | null>(
    (best, row) => row.momPct !== null && (best === null || row.momPct > (best.momPct ?? -Infinity))
      ? row
      : best,
    null,
  );
  const mapPath = useMemo(() => geoPath(geoMercator().fitSize([WIDTH, HEIGHT], shapes)), []);
  const sparkPrices = series.map((point) => point.price);
  const sparkMin = Math.min(...sparkPrices);
  const sparkMax = Math.max(...sparkPrices);
  const sparkPoints = series
    .map((point, index) => {
      const x = 8 + (index / Math.max(1, series.length - 1)) * 304;
      const y = 40 - position(point.price, sparkMin, sparkMax) * 31;
      return `${x},${y}`;
    })
    .join(" ");
  const selectedX = 8 + (selectedIndex / Math.max(1, series.length - 1)) * 304;
  const selectedY = 40 - position(series[selectedIndex]?.price ?? 0, sparkMin, sparkMax) * 31;
  const latestMonthLabel = months.length ? monthLabel(months[months.length - 1]) : "No data";
  const selectedLabel = selectedMonth ? monthLabel(selectedMonth) : "No data";

  function startPlayback() {
    if (playing) {
      setPlaying(false);
      return;
    }
    if (selectedIndex >= months.length - 1) setSelectedIndex(0);
    setPlaying(true);
  }

  function selectIndex(index: number) {
    setPlaying(false);
    setSelectedIndex(index);
  }

  return (
    <div className="price-pulse">
      <div className="pulse-head">
        <div className="pulse-reading">
          <span className="pulse-kicker">PRICE PULSE</span>
          <strong>{selectedLabel}</strong>
          <span className="pulse-national">National · {naira(series[selectedIndex]?.price ?? 0)}</span>
        </div>
        <span className="pulse-count">
          {selectedIndex + 1}<span> / {months.length}</span>
        </span>
      </div>

      <div className="pulse-signal" aria-hidden="true">
        <svg viewBox="0 0 320 48" preserveAspectRatio="none">
          <defs>
            <linearGradient id="pulse-fill" x1="0" x2="0" y1="0" y2="1">
              <stop offset="0%" stopColor="var(--accent)" stopOpacity="0.24" />
              <stop offset="100%" stopColor="var(--accent)" stopOpacity="0" />
            </linearGradient>
          </defs>
          <polygon points={`8,44 ${sparkPoints} 312,44`} fill="url(#pulse-fill)" />
          <polyline points={sparkPoints} className="pulse-line" />
          <line x1={selectedX} x2={selectedX} y1="4" y2="43" className="pulse-playhead" />
          <circle cx={selectedX} cy={selectedY} r="4" className="pulse-point" />
        </svg>
      </div>

      <input
        className="pulse-range"
        type="range"
        min={0}
        max={Math.max(0, months.length - 1)}
        value={selectedIndex}
        onChange={(event) => selectIndex(Number(event.target.value))}
        aria-label={`Scrub the ${fuel} price history by month`}
        aria-valuetext={selectedLabel}
        disabled={months.length < 2}
      />

      <div className="pulse-controls">
        <div className="pulse-endpoints" aria-hidden="true">
          <span>{months.length ? monthLabel(months[0]) : "—"}</span>
          <span>{latestMonthLabel}</span>
        </div>
        <div className="pulse-actions">
          <button
            className="pulse-play"
            type="button"
            onClick={startPlayback}
            disabled={months.length < 2}
            aria-label={playing ? "Pause map playback" : "Play map history"}
          >
            {playing ? <FiPause aria-hidden="true" /> : <FiPlay aria-hidden="true" />}
            <span>{playing ? "Pause" : "Play history"}</span>
          </button>
          <div className="pulse-modes" role="group" aria-label="Map colour mode">
            <button type="button" aria-pressed={mode === "price"} onClick={() => setMode("price")}>
              Price
            </button>
            <button
              type="button"
              aria-pressed={mode === "movement"}
              onClick={() => setMode("movement")}
            >
              Monthly change
            </button>
          </div>
        </div>
      </div>

      {mode === "movement" && largestIncrease?.momPct !== null && largestIncrease?.momPct !== undefined && (
        <div className="pulse-insight" aria-live="polite">
          <span className="pulse-insight-label">Largest increase</span>
            <Link href={`/state/${largestIncrease.code}${productQuery}`}>
            {largestIncrease.name} <strong>{signedPercent(largestIncrease.momPct)}</strong>
          </Link>
        </div>
      )}

      <figure className="map">
        <svg
          viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
          role="img"
        aria-label={`Nigeria state ${mode === "price" ? "price levels" : `monthly ${fuel} price changes`} for ${selectedLabel}`}
        >
          {shapes.features.map((feature) => {
            const { code, name } = feature.properties;
            const row = selectedRows.find((item) => item.code === code);
            const fill = row
              ? mode === "price"
                ? priceColor(position(row.price, minPrice, maxPrice))
                : movementColor(row.momPct, maxMovement)
              : "var(--nodata)";
            const detail = row
              ? `${naira(row.price)}${row.momPct === null ? "" : ` · ${signedPercent(row.momPct)} month-on-month`}`
              : "no data";
            return (
              <Link key={code} href={`/state/${code}${productQuery}`} aria-label={`${name}: ${detail}`}>
                <path d={mapPath(feature) ?? ""} fill={fill}>
                  <title>{`${name}: ${detail}`}</title>
                </path>
              </Link>
            );
          })}
        </svg>
        {mode === "price" ? (
          <figcaption className="legend">
            <span>{naira(minPrice)}</span>
            <span className="bar" style={{ background: legendGradient() }} aria-hidden="true" />
            <span>{naira(maxPrice)}</span>
          </figcaption>
        ) : (
          <figcaption className="legend movement-legend">
            <span>Decrease</span>
            <span className="bar" aria-hidden="true" />
            <span>Increase</span>
          </figcaption>
        )}
      </figure>
    </div>
  );
}
