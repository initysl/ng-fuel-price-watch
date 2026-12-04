import { direction, pct } from "@/lib/format";

/** A percentage change, coloured: rises are red (prices going up hurts), falls green. */
export function Change({ value }: { value: number | null | undefined }) {
  return <span className={direction(value)}>{pct(value)}</span>;
}
