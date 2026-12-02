-- Every (state, month) whose price changed between one edition and the next.
-- Reads the core table, not fuel_price_latest, because the latest view hides older editions.
-- Expected to be empty: NBS has never revised a number (D7).
CREATE OR REPLACE VIEW mart.revisions AS
WITH ordered AS (
    SELECT product_code,
           state_code,
           price_month,
           report_vintage,
           avg_price_ngn,
           LAG(report_vintage) OVER w AS previous_vintage,
           LAG(avg_price_ngn)  OVER w AS previous_price_ngn
    FROM core.fact_fuel_price_state
    WINDOW w AS (
        PARTITION BY product_code, state_code, price_month
        ORDER BY report_vintage
    )
)
SELECT product_code,
       state_code,
       price_month,
       previous_vintage,
       report_vintage                                            AS new_vintage,
       previous_price_ngn,
       avg_price_ngn                                             AS new_price_ngn,
       avg_price_ngn - previous_price_ngn                        AS change_ngn,
       (avg_price_ngn / previous_price_ngn - 1) * 100            AS change_pct
FROM ordered
WHERE previous_price_ngn IS NOT NULL
  AND avg_price_ngn <> previous_price_ngn;

COMMENT ON VIEW mart.revisions IS 'Values that changed between consecutive editions of the same (state, month). Empty while NBS never revises (D7).';