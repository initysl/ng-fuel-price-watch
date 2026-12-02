-- Which states are always expensive or always cheap: months in the top 5 and bottom 5 over
-- the latest 12 months of data for each product. The window is measured from the newest
-- month loaded, not from today's date, so it still works when NBS is late.
CREATE OR REPLACE VIEW mart.persistence_12m AS
WITH bounds AS (
    SELECT product_code, MAX(price_month) AS latest_month
    FROM mart.state_monthly
    GROUP BY product_code
)
SELECT sm.product_code,
       sm.state_code,
       sm.state_name,
       b.latest_month,
       COUNT(*)                                          AS months_in_window,
       COUNT(*) FILTER (WHERE sm.rank_expensive <= 5)    AS months_top5,
       COUNT(*) FILTER (WHERE sm.rank_cheapest  <= 5)    AS months_bottom5
FROM mart.state_monthly AS sm
JOIN bounds AS b
  ON b.product_code = sm.product_code
WHERE sm.price_month > CAST(b.latest_month - INTERVAL '12 months' AS date)
GROUP BY sm.product_code, sm.state_code, sm.state_name, b.latest_month;

COMMENT ON VIEW mart.persistence_12m IS 'Per state: months in the 5 most and 5 least expensive over the latest 12 months of data.';