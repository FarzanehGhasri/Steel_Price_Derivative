-- Daily observations are separate for each source/resource.
-- API payloads must pass the TGJU history parser before insertion.
-- Currency and units are not inferred across resources.

CREATE TABLE public.tgju_zinc_observations (
    observed_on date PRIMARY KEY,
    jalali_date text NOT NULL,
    open numeric,
    low numeric,
    high numeric,
    close numeric,
    row_sha256 text NOT NULL CHECK (row_sha256 ~ '^[0-9a-f]{64}$'),
    ohlc_valid boolean NOT NULL,
    snapshot_id bigint NOT NULL REFERENCES public.tgju_zinc(id),
    first_seen_at timestamptz NOT NULL DEFAULT now(),
    last_changed_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE public.tgju_tin_observations (
    observed_on date PRIMARY KEY,
    jalali_date text NOT NULL,
    open numeric,
    low numeric,
    high numeric,
    close numeric,
    row_sha256 text NOT NULL CHECK (row_sha256 ~ '^[0-9a-f]{64}$'),
    ohlc_valid boolean NOT NULL,
    snapshot_id bigint NOT NULL REFERENCES public.tgju_tin(id),
    first_seen_at timestamptz NOT NULL DEFAULT now(),
    last_changed_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE public.tgju_gas_observations (
    observed_on date PRIMARY KEY,
    jalali_date text NOT NULL,
    open numeric,
    low numeric,
    high numeric,
    close numeric,
    row_sha256 text NOT NULL CHECK (row_sha256 ~ '^[0-9a-f]{64}$'),
    ohlc_valid boolean NOT NULL,
    snapshot_id bigint NOT NULL REFERENCES public.tgju_gas(id),
    first_seen_at timestamptz NOT NULL DEFAULT now(),
    last_changed_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE public.tgju_dollar_observations (
    observed_on date PRIMARY KEY,
    jalali_date text NOT NULL,
    open numeric,
    low numeric,
    high numeric,
    close numeric,
    row_sha256 text NOT NULL CHECK (row_sha256 ~ '^[0-9a-f]{64}$'),
    ohlc_valid boolean NOT NULL,
    snapshot_id bigint NOT NULL REFERENCES public.tgju_dollar(id),
    first_seen_at timestamptz NOT NULL DEFAULT now(),
    last_changed_at timestamptz NOT NULL DEFAULT now()
);

