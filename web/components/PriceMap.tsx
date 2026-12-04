import type { FeatureCollection, Geometry } from "geojson";
import { geoMercator, geoPath } from "d3-geo";
import Link from "next/link";
import states from "@/data/ng-states.json";
import { naira } from "@/lib/format";
import { legendGradient, position, priceColor } from "@/lib/scale";
import type { StateRow } from "@/lib/types";

// Boundaries: Natural Earth (public domain), simplified. Rendered on the server as plain SVG,
// so the map costs no client-side JavaScript. Each state links to its page.
const shapes = states as unknown as FeatureCollection<Geometry, { code: string; name: string }>;
const WIDTH = 640;
const HEIGHT = 560;

export function PriceMap({ rows }: { rows: StateRow[] }) {
  const toPath = geoPath(geoMercator().fitSize([WIDTH, HEIGHT], shapes));
  const byCode = new Map(rows.map((r) => [r.code, r]));
  const prices = rows.map((r) => r.price);
  const min = Math.min(...prices);
  const max = Math.max(...prices);

  return (
    <figure className="map">
      <svg
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        role="img"
        aria-label="Map of Nigeria coloured by average petrol price in each state"
      >
        {shapes.features.map((feature) => {
          const { code, name } = feature.properties;
          const row = byCode.get(code);
          const fill = row ? priceColor(position(row.price, min, max)) : "var(--nodata)";
          return (
            <Link key={code} href={`/state/${code}`}>
              <path d={toPath(feature) ?? ""} fill={fill}>
                <title>{`${name}: ${row ? naira(row.price) : "no data"}`}</title>
              </path>
            </Link>
          );
        })}
      </svg>
      {rows.length > 0 && (
        <figcaption className="legend">
          <span>{naira(min)}</span>
          <span className="bar" style={{ background: legendGradient() }} aria-hidden="true" />
          <span>{naira(max)}</span>
        </figcaption>
      )}
    </figure>
  );
}
