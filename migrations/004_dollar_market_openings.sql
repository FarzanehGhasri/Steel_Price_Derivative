-- Store the provider's first daily rate, not the quote at a fixed clock hour.
-- source_quote_at is the dated quote used to verify the market date. It is NOT
-- an inferred timestamp for the actual opening event.
CREATE TABLE public.tgju_dollar_openings (
    market_date date PRIMARY KEY,
    opening_price numeric NOT NULL CHECK (opening_price > 0),
    currency text NOT NULL DEFAULT 'IRR' CHECK (currency = 'IRR'),
    source_quote_at timestamptz NOT NULL,
    recorded_at timestamptz NOT NULL DEFAULT now(),
    evidence jsonb NOT NULL,
    CHECK ((source_quote_at AT TIME ZONE 'Asia/Tehran')::date = market_date)
);

-- One readable opening-price series: confirmed live events take precedence;
-- older history supplies its open column without inventing publication times.
CREATE VIEW public.tgju_dollar_morning_prices AS
SELECT market_date, opening_price, currency, source_quote_at, recorded_at,
       'live_opening'::text AS source_kind
FROM public.tgju_dollar_openings
UNION ALL
SELECT o.observed_on, o.open, 'IRR'::text, NULL::timestamptz, o.first_seen_at,
       'history_open'::text
FROM public.tgju_dollar_observations AS o
WHERE o.open > 0
  AND NOT EXISTS (
      SELECT 1 FROM public.tgju_dollar_openings AS live
      WHERE live.market_date = o.observed_on
  );
