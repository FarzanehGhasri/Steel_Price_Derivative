"""Apply ordered SQL files atomically and track their checksums."""
import hashlib
import logging
from pathlib import Path

from .config import PROJECT_ROOT

logger = logging.getLogger(__name__)
MIGRATIONS_DIRECTORY = PROJECT_ROOT / "migrations"


def apply_migrations(connection, directory: Path = MIGRATIONS_DIRECTORY) -> int:
    files = sorted(directory.glob("[0-9][0-9][0-9]_*.sql"))
    if not files:
        raise ValueError("No database migration files found")
    versions = [path.name.split("_", 1)[0] for path in files]
    if len(set(versions)) != len(versions):
        raise ValueError("Migration numbers must be unique")

    count = 0
    with connection.transaction():
        # Serialize runners on this database; release on commit or rollback.
        connection.execute("SELECT pg_advisory_xact_lock(684126590)")
        connection.execute("""
            CREATE TABLE IF NOT EXISTS public.schema_migrations (
                name text PRIMARY KEY,
                checksum text NOT NULL,
                applied_at timestamptz NOT NULL DEFAULT now()
            )
        """)
        applied = dict(connection.execute(
            "SELECT name, checksum FROM public.schema_migrations"
        ).fetchall())
        names = {path.name for path in files}
        if applied.keys() - names:
            raise ValueError("Previously applied migration files are missing")
        for path in files:
            # Normalize line endings when code moves between Windows and Ubuntu.
            content = path.read_text(encoding="utf-8")
            checksum = hashlib.sha256(content.encode("utf-8")).hexdigest()
            if path.name in applied:
                if applied[path.name] != checksum:
                    raise ValueError(f"Applied migration was edited: {path.name}")
                continue
            if applied and path.name < max(applied):
                raise ValueError("New migrations must follow all applied migrations")
            connection.execute(content)
            connection.execute(
                "INSERT INTO public.schema_migrations (name, checksum) VALUES (%s, %s)",
                (path.name, checksum),
            )
            count += 1
            logger.info("Applied migration %s", path.name)
    return count
