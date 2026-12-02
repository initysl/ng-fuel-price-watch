-- Zone averages for every month, computed from the states using dim_state.zone.
-- NBS publishes zone figures for the current month only, and its Jan 2025 North Central
-- figure is an arithmetic error (D6), so we compute them ourselves.
CREATE OR REPLACE VIEW mart.zone_monthly AS
WITH zone_avg AS (
    SELECT l.product_code,
           s.zone,
           l.price_month,
           AVG(l.avg_price_ngn) AS avg_price_ngn,
           COUNT(*)             AS n_states
    FROM mart.fuel_price_latest AS l
    JOIN core.dim_state AS s
      ON s.state_code = l.state_code
    GROUP BY l.product_code, s.zone, l.price_month
)
SELECT z.product_code,
       z.zone,
       z.price_month,
       z.avg_price_ngn,
       z.n_states,
       (z.avg_price_ngn / p.avg_price_ngn - 1) * 100 AS mom_pct
FROM zone_avg AS z
LEFT JOIN zone_avg AS p
  ON p.product_code = z.product_code
 AND p.zone         = z.zone
 AND p.price_month  = CAST(z.price_month - INTERVAL '1 month' AS date);

COMMENT ON VIEW mart.zone_monthly IS 'Mean of the states in each zone, every month. Computed, not the NBS published zone figure (D6).';