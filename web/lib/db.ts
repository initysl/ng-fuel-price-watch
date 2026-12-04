import "server-only";
import { Pool, types } from "pg";

// Dates stay 'YYYY-MM-DD' strings (no timezone shift), numerics become numbers and counts
// become numbers. Without these parsers pg returns Date objects and strings.
types.setTypeParser(types.builtins.DATE, (value) => value);
types.setTypeParser(types.builtins.NUMERIC, (value) => Number.parseFloat(value));
types.setTypeParser(types.builtins.INT8, (value) => Number.parseInt(value, 10));

const url = process.env.DATABASE_URL_READONLY;
if (!url) {
  throw new Error("DATABASE_URL_READONLY is not set. Copy .env.example to .env.local.");
}

// One pool per server process. Small on purpose: the web_reader role has a connection limit,
// and `next build` runs several workers at once.
const globalForPool = globalThis as unknown as { __fuelwatchPool?: Pool };

export const pool =
  globalForPool.__fuelwatchPool ??
  new Pool({
    connectionString: url,
    max: 3,
    idleTimeoutMillis: 10_000,
    connectionTimeoutMillis: 10_000,
  });

if (process.env.NODE_ENV !== "production") globalForPool.__fuelwatchPool = pool;
