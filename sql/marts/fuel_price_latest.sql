-- The best current value for each (product, state, month): the row from the newest edition.
-- Every other mart reads this view, so nobody downstream has to think about vintages.
-- PARTITION BY has price_month but not report_vintage. We want one row per month, and
-- the vintages are what we are choosing between.
CREATE OR REPLACE VIEW mart.fuel_price_latest AS
WITH ranked AS (
    SELECT f.product_code,
           f.state_code,
           f.price_month,
           f.report_vintage,
           f.avg_price_ngn,
           f.source_file_id,
           ROW_NUMBER() OVER (
               PARTITION BY f.product_code, f.state_code, f.price_month
               ORDER BY f.report_vintage DESC
           ) AS rn
    FROM core.fact_fuel_price_state AS f
)
SELECT product_code,
       state_code,
       price_month,
       report_vintage,
       avg_price_ngn,
       source_file_id
FROM ranked
WHERE rn = 1;

COMMENT ON VIEW mart.fuel_price_latest IS 'Newest edition of every (product, state, month). Full precision; round only for display.';