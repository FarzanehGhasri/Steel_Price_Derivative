"""PostgreSQL persistence with explicit provider/resource table routing."""
from collections.abc import Mapping, Sequence, Set
from datetime import date
from typing import Any, Protocol

from psycopg import sql
from psycopg.types.json import Jsonb

from .observations import Observation, payload_hash
from .openings import MarketOpening


class SnapshotStore(Protocol):
    def save(self, provider: str, resource: str, payload: Any) -> int: ...


class PostgresSnapshotStore:
    def __init__(self, connection, tables: Mapping[tuple[str, str], str]):
        self.connection = connection
        self.tables = dict(tables)

    def save(self, provider: str, resource: str, payload: Any) -> int:
        try:
            table = self.tables[(provider, resource)]
        except KeyError:
            raise ValueError(f"No table configured for {provider}/{resource}") from None
        with self.connection.transaction():
            digest = payload_hash(payload)
            result = self.connection.execute(
                sql.SQL("INSERT INTO {} (payload, payload_sha256) VALUES (%s, %s) "
                        "ON CONFLICT (payload_sha256) DO UPDATE "
                        "SET last_seen_at = now() RETURNING id").format(
                    sql.Identifier("public", table)
                ),
                (Jsonb(payload), digest),
            ).fetchone()
            return result[0]


class ObservationStore(Protocol):
    def existing_dates(self, provider: str, resource: str) -> Set[date]: ...

    def append(self, provider: str, resource: str, snapshot_id: int,
               observations: Sequence[Observation]) -> int: ...


class PostgresObservationStore:
    """Append missing market dates without overwriting already collected values."""

    def __init__(self, connection, tables: Mapping[tuple[str, str], str]):
        self.connection = connection
        self.tables = dict(tables)

    def _table(self, provider: str, resource: str):
        try:
            return sql.Identifier("public", self.tables[(provider, resource)])
        except KeyError:
            raise ValueError(f"No observations table configured for {provider}/{resource}") from None

    def existing_dates(self, provider: str, resource: str) -> Set[date]:
        rows = self.connection.execute(
            sql.SQL("SELECT observed_on FROM {}").format(self._table(provider, resource))
        ).fetchall()
        return {row[0] for row in rows}

    def append(self, provider: str, resource: str, snapshot_id: int,
               observations: Sequence[Observation]) -> int:
        table = self._table(provider, resource)
        if not observations:
            return 0
        query = sql.SQL("""
            INSERT INTO {} (observed_on, jalali_date, open, low, high, close,
                           row_sha256, ohlc_valid, snapshot_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (observed_on) DO NOTHING
        """).format(table)
        with self.connection.transaction():
            with self.connection.cursor() as cursor:
                cursor.executemany(query, (
                    (row.observed_on, row.jalali_date, row.open, row.low, row.high,
                     row.close, row.row_sha256, row.ohlc_valid, snapshot_id)
                    for row in observations
                ))
                return cursor.rowcount


class PostgresOpeningStore:
    """Keep the first confirmed opening per market date immutable."""

    def __init__(self, connection):
        self.connection = connection

    def exists(self, market_date: date) -> bool:
        return self.connection.execute(
            "SELECT EXISTS (SELECT 1 FROM public.tgju_dollar_openings WHERE market_date = %s)",
            (market_date,),
        ).fetchone()[0]

    def save(self, opening: MarketOpening) -> int:
        with self.connection.transaction():
            result = self.connection.execute("""
                INSERT INTO public.tgju_dollar_openings
                    (market_date, opening_price, source_quote_at, evidence)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (market_date) DO NOTHING
                RETURNING market_date
            """, (opening.market_date, opening.opening_price,
                  opening.source_quote_at, Jsonb(opening.evidence))).fetchone()
            return 1 if result is not None else 0
