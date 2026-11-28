# Steel Derivative Project Guide

## Purpose and current status

Collect TGJU and future provider data, retain source evidence, and build daily datasets for later steel-price modeling. Each source/resource has separate tables. Fetching, persistence, schema changes, scheduling, training, and prediction remain distinct responsibilities.

The Ubuntu server is `172.18.1.21` (`sppdb@sppdbsrv-01`), with 4 CPUs, 1.9 GiB RAM, and 1.7 GiB swap. PostgreSQL 14's `main` cluster was confirmed online on port 5432. The database `steel_derivative` and login `steel_app_new` already exist and have been tested by the user. No database recreation is needed.

Code and three SQL migrations are prepared locally in `E:\SteelPriceDerivative`. 34 offline tests pass. Applying the migrations, importing live data, running systemd, and connecting pgAdmin are pending server verification. A direct SSH attempt from the assistant's execution environment timed out, so no deployment or scheduler installation has been performed remotely. See [DEPLOYMENT.md](DEPLOYMENT.md) for commands to execute from your Windows and Ubuntu terminals.

## Daily behavior

```text
Initial run                       Later daily runs
    |                                    |
Call all registered APIs           Call the same APIs
    |                                    |
Preserve raw response              Preserve/deduplicate raw response
    |                                    |
Read stored date sets              Read stored date sets
    |                                    |
Parse all missing dates            Parse only missing dates
    |                                    |
Insert returned history            Insert newly available and delayed dates
```

The same `python -m steel_prices import` command handles first loads and incremental loads. Only market dates earlier than the current Asia/Tehran calendar date are eligible for daily observations. Today and future dates are deferred. Their raw API responses are still preserved in PostgreSQL. On the following day, a previously deferred row becomes eligible automatically. This avoids freezing an incomplete 11 AM daily price, but is a calendar cutoff rather than a provider guarantee of final settlement values. It reads API responses directly and writes to PostgreSQL. The only application commands are `migrate` and `import`. Five resources run sequentially; a failure does not prevent attempts for the others. A failed resource makes the process exit nonzero.

No server-side TGJU date filter has been verified. Full history may be downloaded each time, while only missing dates are parsed into daily observations and inserted. The collector checks all missing dates, not only dates after `MAX(observed_on)`, so late-arriving history is included. Declared response counts must match the returned rows when count metadata is present; unexpected pagination causes a resource error instead of a false success.

Daily observations are append-only: a date already stored is not updated or deleted. Upstream corrections remain available in distinct raw snapshots for a separate future reconciliation job. Replaying a partial response does not delete dates absent from that response. There is one observation per market date per resource; this is a daily-data contract, not an intraday schema.

## Project structure

```text
steel-price-project/
├── .env                         # Private configuration; not transferred in archive
├── .env.example                 # Placeholders only
├── requirements.txt
├── schema.sql                   # Legacy initial raw-table bootstrap only
├── migrations/
│   ├── 001_create_tgju_tables.sql
│   ├── 002_snapshot_hashes_and_oil_observations.sql
│   └── 003_remaining_tgju_observations.sql
├── steel_prices/
│   ├── __main__.py              # CLI and dependency wiring
│   ├── config.py                # Settings validation
│   ├── http.py                  # Shared User-Agent and retry policy
│   ├── providers.py             # Provider contract and TGJU adapter
│   ├── sources.py               # Provider registration and destinations
│   ├── observations.py          # History parsing and canonical JSON hashing
│   ├── importer.py              # Fetch/preserve/parse/append orchestration
│   ├── storage.py               # Raw snapshots and observation persistence
│   ├── locking.py               # Session lock for collection jobs
│   └── migrations.py            # Transactional migrations and checksum ledger
├── deploy/systemd/
│   ├── steel-price-collector.service
│   └── steel-price-collector.timer
├── sql/inspect_data.sql          # Actual row counts, latest rows, provenance
├── scripts/package_project.py    # Transfer archive without private credentials
├── tests/                       # In-memory test data and regression tests
├── README.md
├── PROJECT_GUIDE.md
├── ARCHITECTURE.md
└── DEPLOYMENT.md
```

## Resources and API destinations

All URLs use the prefix `https://api.tgju.org/v1/market/indicator/summary-table-data/`.

| Resource | Endpoint suffix | Raw table | Observation table |
| --- | --- | --- | --- |
| Oil | `energy-crude-oil` | `tgju_oil` | `tgju_oil_observations` |
| Zinc | `base_global_zinc` | `tgju_zinc` | `tgju_zinc_observations` |
| Tin | `base_global_tin` | `tgju_tin` | `tgju_tin_observations` |
| Gas | `energy-natural-gas` | `tgju_gas` | `tgju_gas_observations` |
| Dollar | `price_dollar_rl` | `tgju_dollar` | `tgju_dollar_observations` |

Raw tables contain an identity `id`, first acquisition time `fetched_at`, parsed `payload jsonb`, canonical `payload_sha256`, and `last_seen_at`. New identical responses reuse the snapshot ID and refresh `last_seen_at`. Legacy snapshots retain NULL hashes and are not retroactively deduplicated. Hashing covers the full parsed response, including envelope metadata; it does not preserve or hash original HTTP bytes.

Observation tables contain `observed_on` (primary key), `jalali_date`, exact numeric `open`, `low`, `high`, `close`, `row_sha256`, `ohlc_valid`, `snapshot_id`, `first_seen_at`, and `last_changed_at`. The foreign key references that resource's raw table, so snapshot provenance cannot accidentally point to a different resource. `last_changed_at` is retained for compatibility with the earlier schema; the append-only collector does not change existing observations.

## TGJU history contract

The oil response excerpt has eight fields, confirmed against the [TGJU oil history headers](https://www.tgju.org/profile/energy-crude-oil/history):

| Index | Meaning | Example from the supplied oil row |
| --- | --- | --- |
| 0 | Open | `84.87` |
| 1 | Low | `82.6149` |
| 2 | High | `86.47` |
| 3 | Close | `83.3419` |
| 4 | Change, including HTML markup | Retained in raw JSON |
| 5 | Change percent, including HTML markup | Retained in raw JSON |
| 6 | Gregorian market date | `2026/11/27` |
| 7 | Jalali date text | `1405/09/06` |

The shared TGJU adapter expects the same table contract for all five endpoints and validates it during collection. Only oil has a real supplied API excerpt so far; the other four still need successful live-server verification. The parser does not infer or convert currencies and units across resources. TGJU identifies oil as USD per barrel; check each other resource's metadata before comparing prices or building features.

Prices are converted directly to Decimal/numeric, avoiding binary float rounding for string prices. Explicit missing markers become NULL and invalid OHLC ranges are flagged, not repaired. Invalid new-row dates, malformed numeric values, or duplicate dates fail that resource's observation batch. Already stored dates are skipped before re-parsing price values. Raw provenance commits before parsing, so a new-row parser failure does not discard the successful response. The Jalali text is format-checked but not calendar-converted or cross-validated.

The supplied excerpt reports 11,143 oil records. Two in-memory Python rows are used for parser regression tests; no downloaded market-data files are part of the project. The excerpt does not establish the live database count.

## SOLID and DRY

- Configuration, HTTP policy, provider parsing, orchestration, storage, migrations, and scheduling each have a specific responsibility.
- The importer depends on small provider/store protocols. The CLI wires concrete dependencies.
- New providers own fetching and parsing. No provider-specific branches are needed in the importer.
- Resources declare their raw destinations once; observation destinations follow the `_observations` convention.
- Shared persistence handles every configured resource. SQL identifiers are quoted and values use parameters.
- Daily dates are protected by primary keys and `ON CONFLICT DO NOTHING` as well as application-side filtering.

To add a source, implement `Provider` (`name`, `resources`, `fetch`, `parse`), register it in `sources.py`, and add its raw/observation tables in the next migration. Its parser must return the daily Observation contract. A source with a different data model needs an appropriate separate contract/store rather than forcing unrelated data into OHLC columns. Duplicate resource routes and shared table destinations are rejected.

## Configuration and migrations

The app reads separate `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, and `DB_PASSWORD` values from private `.env`, with runtime environment variables taking precedence. Password expansion is disabled and password fields are hidden from settings representations. Use `chmod 600 .env` on Ubuntu. Do not commit passwords or put them in `.env.example`.

Apply pending SQL using `python -m steel_prices migrate`. A transaction makes pending changes atomic, a database advisory lock serializes migration runners, and the ledger records filenames/checksums. Never edit or remove applied files; add the next numbered migration. Do not add transaction-control or psql backslash commands inside numbered migrations.

Existing raw tables from migration 001 are preserved. Migration 002 adds hashes/last-seen metadata and oil observations. Migration 003 creates the remaining four observation tables. The compatibility `schema.sql` does not apply the later migrations; always run the Python migration command before this collector version.

## Schedule and operations

The prepared timer runs at **11:00 AM Asia/Tehran every day**, including weekends. `Persistent=true` allows a catch-up invocation after downtime. A PostgreSQL session advisory lock prevents overlapping application collection commands, including manual ones. Other database clients do not automatically honor this lock.

The service runs as `sppdb` from `/home/sppdb/steel-price-project`, reads that project's `.env`, and limits the job to 512 MiB RAM and 30 minutes. It uses a read-only filesystem view and writes logs to journald. GET requests use timeouts, an explicit User-Agent, and up to three retries with backoff for network failures and 429/selected 5xx responses, respecting Retry-After.

Installation and enablement still need execution on Ubuntu. Verify the manual import before enabling the timer. Plan retention and backups for growing raw snapshots. Before unattended production use, separate schema ownership from a restricted runtime role with SELECT/INSERT on observation tables, SELECT/INSERT plus UPDATE of last-seen metadata on raw tables, and required sequence USAGE. Import-run/revision tracking and alert delivery are future work; current operational results are in journald and SQL row-count queries.

## Future ML

Keep ingestion, training, and prediction as separate jobs. Build validated observations and versioned feature datasets with explicit availability cutoffs. Initial historical acquisition does not prove that the exact values were available historically. These first-seen daily observations are not a complete point-in-time revision ledger.

Use the existing PostgreSQL installation and a Python virtual environment on this 1.9-GiB server. Docker is optional later. Train substantial models on a workstation or larger machine and use MLflow there for experiments and artifacts. Benchmark the selected model before deploying predictions here. Defer Airflow until workflow/backfill requirements justify a larger orchestration environment.

See [ARCHITECTURE.md](ARCHITECTURE.md) for the deployment choices and [DEPLOYMENT.md](DEPLOYMENT.md) for actual commands and pgAdmin setup.
