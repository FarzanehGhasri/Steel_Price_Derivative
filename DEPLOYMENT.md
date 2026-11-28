# Run the collector on Ubuntu and view it in pgAdmin

Server: `172.18.1.21`; Ubuntu user: `sppdb`; project: `/home/sppdb/steel-price-project`.
The existing PostgreSQL database is `steel_derivative`, owned by `steel_app_new`.
Do not recreate that database. pgAdmin is a client: registering the server lets
you access the existing database; it does not create a new database.

## 1. Transfer the finished files from Windows

Run in Windows PowerShell, or a local PowerShell terminal in VS Code:

```powershell
cd E:\SteelPriceDerivative
python scripts/package_project.py
scp dist/steel-price-project.tar.gz sppdb@172.18.1.21:
```

Use your Ubuntu SSH password if prompted. The archive includes application code,
migrations, deployment units, tests, and documentation. It excludes private `.env`,
credential notes, the Windows virtual environment, and compiled Python caches.

## 2. Unpack and prepare Python on Ubuntu

Run in the Ubuntu terminal:

```bash
mkdir -p ~/steel-price-project
tar -xzf ~/steel-price-project.tar.gz -C ~/steel-price-project
cd ~/steel-price-project
```

Remove the two obsolete downloaded/test data files if they exist. These exact paths are no longer used by the application:

```bash
rm -f -- /home/sppdb/tgju-oil-sample.json /home/sppdb/steel-price-project/tests/fixtures/tgju_oil_excerpt.json
```

The archive leaves an existing `.env` and `.venv` in place. If the virtual
environment has not been created, run:

```bash
python3 -m venv .venv
```

If Ubuntu says `venv` or `ensurepip` is unavailable, wait for its automatic update
to finish, install the supporting packages, then retry creation:

```bash
sudo apt install python3-venv python3-pip
```

Activate the environment and install the project's dependencies:

```bash
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Preserve any existing configuration and edit it locally:

```bash
cp -n .env.example .env
chmod 600 .env
nano .env
```

Expected settings (replace only the password placeholder with your real password):

```dotenv
DB_HOST=127.0.0.1
DB_PORT=5432
DB_NAME=steel_derivative
DB_USER=steel_app_new
DB_PASSWORD='your_actual_database_password'
```

Save with Ctrl+O, Enter, then Ctrl+X. Do not paste the password into chat.

## 3. Create tables and perform the initial import

From the project directory with the environment active, run each command
separately. Stop and inspect any error before proceeding.

```bash
python -m steel_prices migrate
python -m steel_prices import
```

No manually downloaded JSON file is required. The import command calls all five
APIs and saves missing daily dates earlier than the current Tehran date automatically. Today/future rows are preserved in raw PostgreSQL responses and deferred from the daily tables until the date becomes eligible. Look for five resource log
entries with `inserted=...`. Actual counts depend on each live API response.
If a resource fails, the other resources are still attempted, and the process
exits nonzero. A parsed-data failure leaves its successfully saved raw response
available for inspection.

Run a second time to check idempotence:

```bash
python -m steel_prices import
```

If no newly eligible missing dates are available between runs, each resource should
report `inserted=0`. Existing dates are not overwritten, even if their prices have
changed upstream. New distinct raw responses retain those upstream revisions for
a future reconciliation workflow.

Inspect actual counts in PostgreSQL:

```bash
psql -h 127.0.0.1 -p 5432 -U steel_app_new -d steel_derivative -v ON_ERROR_STOP=1 -f sql/inspect_data.sql
```

Use the PostgreSQL password when prompted. A response that reports more records
than it returns is rejected rather than being presented as a complete backfill.
Date-filtering or pagination support has not been assumed: full history may be
downloaded, but only dates missing from the database are inserted.

## 4. Connect pgAdmin on Windows

Open another Windows PowerShell terminal and start the tunnel:

```powershell
ssh -N -L 127.0.0.1:15432:127.0.0.1:5432 sppdb@172.18.1.21
```

Use your Ubuntu password if prompted. A connected `ssh -N` session normally
shows no further prompt; leave the terminal open while using pgAdmin.

In pgAdmin, right-click **Servers > Register > Server**. On General, set
Name to `Steel Derivative Ubuntu`. On Connection, enter:

| Field | Value |
| --- | --- |
| Host name/address | `127.0.0.1` |
| Port | `15432` |
| Maintenance database | `steel_derivative` |
| Username | `steel_app_new` |
| Password | Your PostgreSQL password |

Save the server registration. The SSH username/password and PostgreSQL
username/password are different credentials. If the tunnel is already managed
in PowerShell, do not also enable a second SSH tunnel in pgAdmin.

Expand **Steel Derivative Ubuntu > Databases > steel_derivative > Schemas >
public > Tables**. Right-click Tables and Refresh if necessary.

Use these five tables for readable daily data:

```text
tgju_oil_observations
tgju_zinc_observations
tgju_tin_observations
tgju_gas_observations
tgju_dollar_observations
```

Right-click a table and choose **View/Edit Data > First 100 Rows**, or open the
database's Query Tool and run:

```sql
SELECT observed_on, jalali_date, open, low, high, close, ohlc_valid
FROM public.tgju_oil_observations
ORDER BY observed_on DESC
LIMIT 20;
```

The similarly named tables without `_observations` hold raw JSON snapshots.
`sql/inspect_data.sql` includes counts for all resources and provenance queries.

## 5. Enable the daily 11:00 AM Tehran schedule

Do this after the manual import works. These commands assume the Ubuntu account
is `sppdb` and the project is in `/home/sppdb/steel-price-project`, matching the
prepared service. The service reads the same `.env`; it does not need an
interactive environment activation.

```bash
cd ~/steel-price-project
systemd-analyze calendar '*-*-* 11:00:00 Asia/Tehran'
sudo install -m 644 deploy/systemd/steel-price-collector.service /etc/systemd/system/steel-price-collector.service
sudo install -m 644 deploy/systemd/steel-price-collector.timer /etc/systemd/system/steel-price-collector.timer
sudo systemctl daemon-reload
sudo systemd-analyze verify /etc/systemd/system/steel-price-collector.service /etc/systemd/system/steel-price-collector.timer
sudo systemctl start steel-price-collector.service
sudo journalctl -u steel-price-collector.service -n 60 --no-pager
```

If verification and the service test succeed, enable the timer:

```bash
sudo systemctl enable --now steel-price-collector.timer
systemctl list-timers steel-price-collector.timer --all
```

The timer uses an explicit `Asia/Tehran` timezone. The displayed NEXT column may
use the server's timezone, so a UTC display can differ from 11:00 AM Tehran.
`Persistent=true` allows one catch-up invocation after a missed scheduled run;
the importer then fills all returned missing dates. The service is limited to
512 MiB RAM and 30 minutes per run. A PostgreSQL session lock rejects overlapping
application jobs.

View results after any scheduled run:

```bash
sudo journalctl -u steel-price-collector.service -n 100 --no-pager
```

To stop future scheduled runs:

```bash
sudo systemctl disable --now steel-price-collector.timer
```

## References

- [pgAdmin server connection](https://www.pgadmin.org/docs/pgadmin4/latest/server_dialog.html)
- [systemd timers](https://www.freedesktop.org/software/systemd/man/249/systemd.timer.html)
