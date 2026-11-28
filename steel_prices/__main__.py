"""Run database migrations or collect directly from registered APIs."""
import argparse
import logging
import sys
from datetime import datetime

import psycopg

from .config import DatabaseSettings
from .http import build_session
from .importer import import_provider
from .locking import OPENING_LOCK_ID, collection_lock
from .migrations import apply_migrations
from .openings import TEHRAN, TgjuDollarOpeningSource, collect_dollar_opening
from .sources import build_providers, build_observation_routes, build_table_routes
from .storage import PostgresObservationStore, PostgresOpeningStore, PostgresSnapshotStore


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Steel derivative API collector")
    parser.add_argument("command", nargs="?", default="import",
                        choices=("migrate", "import", "opening"))
    parser.add_argument("--provider", help="Optional registered provider name")
    parser.add_argument("--resource", help="Optional registered resource name")
    args = parser.parse_args(argv)
    if args.command == "migrate" and (args.resource is not None or args.provider is not None):
        parser.error("migrate applies all pending migrations; omit source filters")
    if args.command == "opening" and (args.provider not in (None, "tgju")
                                      or args.resource not in (None, "dollar")):
        parser.error("opening currently supports only tgju/dollar")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s: %(message)s")
    try:
        settings = DatabaseSettings.load()
        if args.command == "migrate":
            with psycopg.connect(**settings.connection_parameters(), autocommit=True) as connection:
                count = apply_migrations(connection)
                logging.info("Database ready; %s migration(s) applied", count)
            return 0
        if args.command == "opening":
            with psycopg.connect(**settings.connection_parameters(), autocommit=True) as connection:
                with collection_lock(connection, OPENING_LOCK_ID), build_session() as session:
                    collect_dollar_opening(TgjuDollarOpeningSource(session),
                                          PostgresOpeningStore(connection),
                                          datetime.now(TEHRAN).date())
            return 0
        with build_session() as session:
            providers = build_providers(session)
            active = [provider for provider in providers
                      if (args.provider is None or provider.name == args.provider)
                      and any(args.resource is None or resource.name == args.resource
                              for resource in provider.resources)]
            if not active:
                raise ValueError("No registered source matches the requested filters")
            raw_routes = build_table_routes(providers)
            observation_routes = build_observation_routes(providers)
            with psycopg.connect(**settings.connection_parameters(), autocommit=True) as connection:
                with collection_lock(connection):
                    store = PostgresSnapshotStore(connection, raw_routes)
                    observations = PostgresObservationStore(connection, observation_routes)
                    failures = sum(import_provider(provider, store, args.resource, observations)
                                   for provider in active)
                    return 1 if failures else 0
    except ValueError as exc:
        logging.error("%s", exc)
        return 1
    except psycopg.Error:
        logging.error("Database operation failed. Check connection settings, permissions, "
                      "and whether migrations have been applied.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
