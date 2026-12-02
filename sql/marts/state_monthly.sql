-- One row per (product, state, month): price, change vs last month and last year, rank, and
-- the gap to the national average.
--
-- Month-on-month and year-on-year join to the row whose month is exactly one month or one
-- year earlier, instead of LAG. LAG(..., 12) is wrong if a month is missing, because it
-- returns whatever row happens to be 12 rows back. A join returns NULL in that case.
--
-- national_avg_ngn is the plain mean of the states in that month. NBS publishes exactly that
-- figure (57 of 57 releases), and computing it gives it for every month, not only the three
-- months in each file.
-- rank_expensive 1 is the most expensive state; rank_cheapest 1 is the cheapest.
CREATE OR REPLACE VIEW mart.state_monthly AS
WITH ranked AS (
    SELECT l.product_code,
           l.state_code,
           l.price_month,
           l.report_vintage,
           l.avg_price_ngn,
           RANK() OVER (
               PARTITION BY l.product_code, l.price_month ORDER BY l.avg_price_ngn DESC
           ) AS rank_expensive,
           RANK() OVER (
               PARTITION BY l.product_code, l.price_month ORDER BY l.avg_price_ngn ASC
           ) AS rank_cheapest,
           AVG(l.avg_price_ngn) OVER (
               PARTITION BY l.product_code, l.price_month
           ) AS national_avg_ngn
    FROM mart.fuel_price_latest AS l
)
SELECT r.product_code,
       r.state_code,
       s.state_name,
       s.zone,
       r.price_month,
       r.report_vintage,
       r.avg_price_ngn,
       r.national_avg_ngn,
       r.avg_price_ngn - r.national_avg_ngn                 AS vs_national_ngn,
       (r.avg_price_ngn / r.national_avg_ngn - 1) * 100     AS vs_national_pct,
       (r.avg_price_ngn / m.avg_price_ngn - 1) * 100        AS mom_pct,
       (r.avg_price_ngn / y.avg_price_ngn - 1) * 100        AS yoy_pct,
       r.rank_expensive,
       r.rank_cheapest
FROM ranked AS r
JOIN core.dim_state AS s
  ON s.state_code = r.state_code
LEFT JOIN mart.fuel_price_latest AS m
  ON m.product_code = r.product_code
 AND m.state_code   = r.state_code
 AND m.price_month  = CAST(r.price_month - INTERVAL '1 month' AS date)
LEFT JOIN mart.fuel_price_latest AS y
  ON y.product_code = r.product_code
 AND y.state_code   = r.state_code
 AND y.price_month  = CAST(r.price_month - INTERVAL '1 year' AS date);

COMMENT ON VIEW mart.state_monthly IS 'Per state and month: price, mom_pct and yoy_pct (percent, NULL when the comparison month is missing), ranks and gap to the national mean.';