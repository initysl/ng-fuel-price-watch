/** Colour scale for the map: pale yellow (cheap) to deep red-brown (expensive). */

/** Where value sits between min and max, clamped to 0..1. 0.5 when they are equal. */
export function position(value: number, min: number, max: number): number {
  if (!(max > min)) return 0.5;
  return Math.min(1, Math.max(0, (value - min) / (max - min)));
}

const lerp = (a: number, b: number, t: number) => a + (b - a) * t;

/** t from 0 (cheapest) to 1 (most expensive) as an hsl() colour. */
export function priceColor(t: number): string {
  const x = Math.min(1, Math.max(0, t));
  const h = lerp(48, 8, x);
  const s = lerp(90, 75, x);
  const l = lerp(92, 32, x);
  return `hsl(${h.toFixed(1)} ${s.toFixed(1)}% ${l.toFixed(1)}%)`;
}

/** A CSS gradient for the map legend. */
export function legendGradient(steps = 6): string {
  const stops = Array.from({ length: steps }, (_, i) => priceColor(i / (steps - 1)));
  return `linear-gradient(to right, ${stops.join(", ")})`;
}
