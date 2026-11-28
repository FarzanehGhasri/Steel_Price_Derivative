"""Hold a PostgreSQL session lock across network requests and DB transactions."""
from contextlib import contextmanager

IMPORT_LOCK_ID = 684126591
OPENING_LOCK_ID = 684126592


@contextmanager
def collection_lock(connection, lock_id: int = IMPORT_LOCK_ID):
    locked = connection.execute(
        "SELECT pg_try_advisory_lock(%s)", (lock_id,),
    ).fetchone()[0]
    if not locked:
        raise ValueError("Another collection job is already running")
    try:
        yield
    finally:
        connection.execute("SELECT pg_advisory_unlock(%s)", (lock_id,))
