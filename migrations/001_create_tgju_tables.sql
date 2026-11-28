CREATE TABLE IF NOT EXISTS public.tgju_oil (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    fetched_at timestamptz NOT NULL DEFAULT now(),
    payload jsonb NOT NULL
);
CREATE INDEX IF NOT EXISTS tgju_oil_fetched_at_idx
    ON public.tgju_oil (fetched_at DESC);

CREATE TABLE IF NOT EXISTS public.tgju_zinc (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    fetched_at timestamptz NOT NULL DEFAULT now(),
    payload jsonb NOT NULL
);
CREATE INDEX IF NOT EXISTS tgju_zinc_fetched_at_idx
    ON public.tgju_zinc (fetched_at DESC);

CREATE TABLE IF NOT EXISTS public.tgju_tin (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    fetched_at timestamptz NOT NULL DEFAULT now(),
    payload jsonb NOT NULL
);
CREATE INDEX IF NOT EXISTS tgju_tin_fetched_at_idx
    ON public.tgju_tin (fetched_at DESC);

CREATE TABLE IF NOT EXISTS public.tgju_gas (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    fetched_at timestamptz NOT NULL DEFAULT now(),
    payload jsonb NOT NULL
);
CREATE INDEX IF NOT EXISTS tgju_gas_fetched_at_idx
    ON public.tgju_gas (fetched_at DESC);

CREATE TABLE IF NOT EXISTS public.tgju_dollar (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    fetched_at timestamptz NOT NULL DEFAULT now(),
    payload jsonb NOT NULL
);
CREATE INDEX IF NOT EXISTS tgju_dollar_fetched_at_idx
    ON public.tgju_dollar (fetched_at DESC);
