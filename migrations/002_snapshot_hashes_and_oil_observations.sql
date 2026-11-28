-- Legacy raw rows remain untouched in payload and keep NULL hashes. This avoids
-- deleting duplicates or requiring a new extension to backfill Python hashes.
ALTER TABLE public.tgju_oil
    ADD COLUMN payload_sha256 text UNIQUE CHECK (payload_sha256 ~ '^[0-9a-f]{64}$'),
    ADD COLUMN last_seen_at timestamptz;
ALTER TABLE public.tgju_zinc
    ADD COLUMN payload_sha256 text UNIQUE CHECK (payload_sha256 ~ '^[0-9a-f]{64}$'),
    ADD COLUMN last_seen_at timestamptz;
ALTER TABLE public.tgju_tin
    ADD COLUMN payload_sha256 text UNIQUE CHECK (payload_sha256 ~ '^[0-9a-f]{64}$'),
    ADD COLUMN last_seen_at timestamptz;
ALTER TABLE public.tgju_gas
    ADD COLUMN payload_sha256 text UNIQUE CHECK (payload_sha256 ~ '^[0-9a-f]{64}$'),
    ADD COLUMN last_seen_at timestamptz;
ALTER TABLE public.tgju_dollar
    ADD COLUMN payload_sha256 text UNIQUE CHECK (payload_sha256 ~ '^[0-9a-f]{64}$'),
    ADD COLUMN last_seen_at timestamptz;

UPDATE public.tgju_oil SET last_seen_at = fetched_at;
UPDATE public.tgju_zinc SET last_seen_at = fetched_at;
UPDATE public.tgju_tin SET last_seen_at = fetched_at;
UPDATE public.tgju_gas SET last_seen_at = fetched_at;
UPDATE public.tgju_dollar SET last_seen_at = fetched_at;

ALTER TABLE public.tgju_oil ALTER COLUMN last_seen_at SET DEFAULT now(),
    ALTER COLUMN last_seen_at SET NOT NULL;
ALTER TABLE public.tgju_zinc ALTER COLUMN last_seen_at SET DEFAULT now(),
    ALTER COLUMN last_seen_at SET NOT NULL;
ALTER TABLE public.tgju_tin ALTER COLUMN last_seen_at SET DEFAULT now(),
    ALTER COLUMN last_seen_at SET NOT NULL;
ALTER TABLE public.tgju_gas ALTER COLUMN last_seen_at SET DEFAULT now(),
    ALTER COLUMN last_seen_at SET NOT NULL;
ALTER TABLE public.tgju_dollar ALTER COLUMN last_seen_at SET DEFAULT now(),
    ALTER COLUMN last_seen_at SET NOT NULL;

-- Only oil's API sample and column meanings have been verified so far.
-- Prices are USD per barrel according to TGJU's oil profile.
CREATE TABLE public.tgju_oil_observations (
    observed_on date PRIMARY KEY,
    jalali_date text NOT NULL,
    open numeric,
    low numeric,
    high numeric,
    close numeric,
    row_sha256 text NOT NULL CHECK (row_sha256 ~ '^[0-9a-f]{64}$'),
    ohlc_valid boolean NOT NULL,
    snapshot_id bigint NOT NULL REFERENCES public.tgju_oil(id),
    first_seen_at timestamptz NOT NULL DEFAULT now(),
    last_changed_at timestamptz NOT NULL DEFAULT now()
);
