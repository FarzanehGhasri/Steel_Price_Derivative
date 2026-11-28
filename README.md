# Steel Derivative data collector

Collect TGJU history directly into PostgreSQL. The first run inserts all returned dates before the current Tehran date; subsequent runs insert only missing dates, including delayed dates earlier than the latest stored date. Each resource has its own raw and daily-observation tables. No manually downloaded oil file is required.

Start with [DEPLOYMENT.md](DEPLOYMENT.md) to transfer the project to `172.18.1.21`, run it, connect Windows pgAdmin, and enable collection at **11:00 AM Asia/Tehran**.

## Commands on Ubuntu

From `/home/sppdb/steel-price-project`, after configuring `.env` and installing dependencies:

```bash
source .venv/bin/activate
python -m steel_prices migrate
python -m steel_prices import
```

Run only one resource if needed:

```bash
python -m steel_prices import --provider tgju --resource oil
```

`import` performs fetching, raw preservation, validation of missing dates, and incremental insertion in one job. Existing observation dates are not overwritten. Raw snapshots are deduplicated using canonical JSON hashes. The endpoint may still return full history over the network; server-side date filtering/pagination has not been verified. A mismatch between declared and returned row counts fails the resource rather than silently claiming a complete backfill.

## Tables

| Resource | Raw snapshots | Daily observations |
| --- | --- | --- |
| Oil | `tgju_oil` | `tgju_oil_observations` |
| Zinc | `tgju_zinc` | `tgju_zinc_observations` |
| Tin | `tgju_tin` | `tgju_tin_observations` |
| Gas | `tgju_gas` | `tgju_gas_observations` |
| Dollar | `tgju_dollar` | `tgju_dollar_observations` |

All tables are in `public`. `schema_migrations` tracks applied SQL files. Apply all numbered migrations before importing; the legacy `schema.sql` bootstrap creates only the initial raw tables.

## Verification and documentation

```bash
python -m unittest discover -s tests -v
```

34 offline tests cover the parser, first/repeated/incremental loads, delayed history, failures, routing, locks, migration safeguards, configuration, and transport policy. Tests use small Python data structures, not downloaded files. Test counts are not live database counts. Only the oil API excerpt has been manually checked against the provider; the other resources undergo the shared schema validation during the first live run. PostgreSQL migration execution, live endpoint availability, and systemd unit execution still need verification on Ubuntu.

- [Project structure and data contract](PROJECT_GUIDE.md)
- [Deployment, schedule, and pgAdmin walkthrough](DEPLOYMENT.md)
- [Architecture and future ML](ARCHITECTURE.md)
- [SQL for real counts and latest data](sql/inspect_data.sql)

The only application commands are `migrate` and `import`. Current-day rows stay in raw PostgreSQL snapshots and become eligible for daily insertion on the following Tehran calendar date. This avoids freezing an incomplete 11 AM price in the append-only daily tables; it does not guarantee that the provider will never revise earlier dates.
