import "server-only";
import { cache } from "react";
import { unstable_cache } from "next/cache";
import { pool } from "./db";
import type { PersistenceRow, SpreadRow, StateRow, ZoneRow } from "./types";

// The site reads ONLY the mart views, through the read-only web_reader role. It never touches
// core or raw, so it can't depend on how they are laid out. Petrol only for now; the product
// filter is here so diesel can be added later without mixing products.
const PRODUCT = "PMS";

// Keep the read-only monthly data across requests/deploys, with React request memoization
// layered on top so layout and page reads share the same result during a render.
const CACHE_SECONDS = 86_400;

/** Every (state, month) row: about 37 states x 31 months. Small enough to load whole. */
const getCachedStateRows = unstable_cache(async (): Promise<StateRow[]> => {
  const { rows } = await pool.query<StateRow>(
    `SELECT state_code                          AS code,
            state_name                          AS name,
            zone,
            to_char(price_month, 'YYYY-MM-DD')  AS month,
            avg_price_ngn                       AS price,
            national_avg_ngn                    AS national,
            vs_national_pct                     AS "vsNationalPct",
            mom_pct                             AS "momPct",
            yoy_pct                             AS "yoyPct",
            rank_expensive                      AS "rankExpensive",
            rank_cheapest                       AS "rankCheapest"
       FROM mart.state_monthly
      WHERE product_code = $1
      ORDER BY price_month, state_code`,
    [PRODUCT],
  );
  return rows;
}, ["pms-state-rows"], { revalidate: CACHE_SECONDS, tags: ["pms-state-rows"] });

export const getStateRows = cache(getCachedStateRows);

const getCachedZoneRows = unstable_cache(async (): Promise<ZoneRow[]> => {
  const { rows } = await pool.query<ZoneRow>(
    `SELECT zone,
            to_char(price_month, 'YYYY-MM-DD')  AS month,
            avg_price_ngn                       AS price,
            n_states                            AS "nStates",
            mom_pct                             AS "momPct"
       FROM mart.zone_monthly
      WHERE product_code = $1
      ORDER BY price_month, zone`,
    [PRODUCT],
  );
  return rows;
}, ["pms-zone-rows"], { revalidate: CACHE_SECONDS, tags: ["pms-zone-rows"] });

export const getZoneRows = cache(getCachedZoneRows);

const getCachedSpreadRows = unstable_cache(async (): Promise<SpreadRow[]> => {
  const { rows } = await pool.query<SpreadRow>(
    `SELECT to_char(price_month, 'YYYY-MM-DD')  AS month,
            max_price_ngn                       AS max,
            min_price_ngn                       AS min,
            spread_ngn                          AS spread,
            max_min_ratio                       AS ratio,
            most_expensive_state                AS "mostExpensive",
            cheapest_state                      AS cheapest
       FROM mart.price_spread
      WHERE product_code = $1
      ORDER BY price_month`,
    [PRODUCT],
  );
  return rows;
}, ["pms-spread-rows"], { revalidate: CACHE_SECONDS, tags: ["pms-spread-rows"] });

export const getSpreadRows = cache(getCachedSpreadRows);

const getCachedPersistenceRows = unstable_cache(async (): Promise<PersistenceRow[]> => {
  const { rows } = await pool.query<PersistenceRow>(
    `SELECT state_code                              AS code,
            state_name                              AS name,
            to_char(latest_month, 'YYYY-MM-DD')     AS "latestMonth",
            months_in_window                        AS "monthsInWindow",
            months_top5                             AS "monthsTop5",
            months_bottom5                          AS "monthsBottom5"
       FROM mart.persistence_12m
      WHERE product_code = $1
      ORDER BY months_top5 DESC, months_bottom5, state_code`,
    [PRODUCT],
  );
  return rows;
}, ["pms-persistence-rows"], { revalidate: CACHE_SECONDS, tags: ["pms-persistence-rows"] });

export const getPersistenceRows = cache(getCachedPersistenceRows);
