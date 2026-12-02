-- How unequal prices are each month: max, min, the gap, the ratio, and which states.
-- array_agg with ORDER BY picks the state at the top (or bottom) of the ordering. The
-- state_code tie-break makes the answer deterministic if two states ever tie.
CREATE OR REPLACE VIEW mart.price_spread AS
SELECT product_code,
       price_month,
       MAX(avg_price_ngn)                                   AS max_price_ngn,
       MIN(avg_price_ngn)                                   AS min_price_ngn,
       MAX(avg_price_ngn) - MIN(avg_price_ngn)              AS spread_ngn,
       MAX(avg_price_ngn) / MIN(avg_price_ngn)              AS max_min_ratio,
       (ARRAY_AGG(state_code ORDER BY avg_price_ngn DESC, state_code))[1] AS most_expensive_state,
       (ARRAY_AGG(state_code ORDER BY avg_price_ngn ASC,  state_code))[1] AS cheapest_state
FROM mart.fuel_price_latest
GROUP BY product_code, price_month;

COMMENT ON VIEW mart.price_spread IS 'Per month: highest and lowest state price, their gap and ratio, and which states they are.';