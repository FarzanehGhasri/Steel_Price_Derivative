-- Run each statement in pgAdmin's Query Tool for steel_derivative.
SELECT current_database() AS database_name, current_user AS database_user;

-- Dollar's first provider-declared daily rate, in IRR. This is not the rate at
-- a fixed wall-clock hour. source_quote_at is quote-date evidence, not an
-- invented timestamp for the market opening itself.
SELECT market_date, opening_price, currency, source_kind, source_quote_at, recorded_at
FROM public.tgju_dollar_morning_prices
ORDER BY market_date DESC
LIMIT 20;

-- Actual database counts and ranges; this query also works when tables are empty.
SELECT 'oil' AS resource, count(*) AS rows, min(observed_on) AS first_date,
       max(observed_on) AS latest_date,
       count(*) FILTER (WHERE NOT ohlc_valid) AS flagged_rows
FROM public.tgju_oil_observations
UNION ALL
SELECT 'zinc', count(*), min(observed_on), max(observed_on),
       count(*) FILTER (WHERE NOT ohlc_valid)
FROM public.tgju_zinc_observations
UNION ALL
SELECT 'tin', count(*), min(observed_on), max(observed_on),
       count(*) FILTER (WHERE NOT ohlc_valid)
FROM public.tgju_tin_observations
UNION ALL
SELECT 'gas', count(*), min(observed_on), max(observed_on),
       count(*) FILTER (WHERE NOT ohlc_valid)
FROM public.tgju_gas_observations
UNION ALL
SELECT 'dollar', count(*), min(observed_on), max(observed_on),
       count(*) FILTER (WHERE NOT ohlc_valid)
FROM public.tgju_dollar_observations
ORDER BY resource;

-- Daily prices, ready to view directly. Repeat with another resource's table.
SELECT observed_on, jalali_date, open, low, high, close, ohlc_valid
FROM public.tgju_oil_observations
ORDER BY observed_on DESC
LIMIT 20;

-- Provenance for stored oil observations; snapshot IDs are local to each source.
SELECT o.observed_on, o.close, o.first_seen_at, s.id AS snapshot_id, s.fetched_at
FROM public.tgju_oil_observations AS o
JOIN public.tgju_oil AS s ON s.id = o.snapshot_id
ORDER BY o.observed_on DESC
LIMIT 20;
