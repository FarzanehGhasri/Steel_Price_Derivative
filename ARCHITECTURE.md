# Architecture decisions

## One small Ubuntu server initially

The server `172.18.1.21` has 4 CPUs and 1.9 GiB RAM. Keep PostgreSQL host-managed and run the collector in a Python virtual environment. Run resources sequentially. A systemd oneshot service and timer provide daily execution at 11:00 AM Asia/Tehran without requiring Docker, Airflow, or an MLflow service on this host.

Docker remains optional packaging. Substantial model training and MLflow tracking should initially run on a workstation or larger host. Model prediction can move here after measured resource tests. If Airflow becomes necessary for dependent workflows and backfills, give its metadata a separate database/role and suitable host capacity.

## Flow and code boundaries

```text
registered provider adapters
           |
      HTTP fetching
           |
   hashed raw snapshots  <-- provenance retained on parser failure
           |
   stored date-set comparison
           |
  validate missing daily rows
           |
append-only per-resource observations
           |
   future features, training, prediction
```

The composition root creates HTTP/provider/storage dependencies. Fetching and parsing belong to providers; the importer depends on provider/store protocols. The storage layer is shared across explicitly registered destinations. Schema migration is a deployment command, not an automatic side effect of collection. Source-specific response semantics stay outside orchestration.

Raw tables and observation tables remain separate per source/resource, as requested. This permits independent source provenance and future permissions/retention policies. SQL templates and Python persistence remain shared even though tables are distinct. New sources require a provider registration and a migration for their destinations.

## Incremental semantics

The same import command performs first loads and daily loads directly from the APIs. It exposes no downloaded-file input path. Daily rows must be dated before the current Asia/Tehran calendar date; today/future rows remain in raw PostgreSQL snapshots and are deferred from append-only daily observations. It checks the full set of stored dates, including gaps before the maximum date. Existing observations are immutable under routine collection; primary keys and ON CONFLICT DO NOTHING provide database-level duplicate protection. Changed upstream historical values remain in distinct raw snapshots for future explicit reconciliation.

Only missing dates are parsed and inserted. TGJU may still transmit full history: date-filter or pagination support is not assumed. The adapter rejects a response whose declared filtered/total row count differs from the actual returned count. Oil's eight-column mapping is verified against supplied response values kept as in-memory Python test data and TGJU headers; the other endpoints must pass runtime validation and still need a successful live-server check. Prices are not converted between currencies or units.

Snapshot deduplication uses canonical parsed JSON. It is not a byte-exact HTTP archive, and repeated encounter times are summarized in last_seen_at rather than a complete run ledger. Legacy snapshots retain NULL hashes. Observation rows point to the correct source's raw snapshot through foreign keys.

## Reliability and operations

Pending SQL migrations run transactionally, record checksums, and use a database advisory lock. An independent session advisory lock spans complete collection jobs and network waits. HTTP GET retries use backoff and Retry-After; each request has connect/read timeouts and the systemd service imposes a 30-minute run limit. Resource failures do not prevent attempts for other resources, but the job exits nonzero so systemd records failure.

A daily timer with Persistent=true provides one catch-up invocation after downtime. The collector then inserts all available missing dates. Service memory is limited to 512 MiB and logs go to journald. Configure backups, raw-data retention, a restricted runtime role, and monitoring before relying on unattended production use. Initial setup uses the existing owner login; migration and runtime permissions should eventually be separated.

## ML boundary

A market date is not a publication timestamp. Backfilled history acquired today cannot establish what was available before collection began. First-seen observations plus raw snapshots are an evidence base, not a finished point-in-time ML dataset. Feature versioning, availability cutoffs, revision history, time-based evaluation, and model lineage are separate future work. Do not load training dependencies or retrain from the collector.

## Status and references

Code and migrations are prepared locally. Offline tests cover incremental behavior; live migrations, live counts, and systemd execution require Ubuntu verification. See [DEPLOYMENT.md](DEPLOYMENT.md) and [PROJECT_GUIDE.md](PROJECT_GUIDE.md).

- [PostgreSQL conflict handling](https://www.postgresql.org/docs/14/sql-insert.html)
- [systemd timer behavior](https://www.freedesktop.org/software/systemd/man/249/systemd.timer.html)
- [pgAdmin server connection](https://www.pgadmin.org/docs/pgadmin4/latest/server_dialog.html)
- [MLflow tracking](https://mlflow.org/docs/latest/ml/tracking/)
- [Docker Compose](https://docs.docker.com/compose/intro/compose-application-model/)
- [Airflow Docker guide](https://airflow.apache.org/docs/apache-airflow/stable/howto/docker-compose/index.html)
