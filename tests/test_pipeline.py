"""Offline checks for isolation, failure handling, and migration safety."""
import hashlib
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import psycopg

from steel_prices.config import DatabaseSettings
from steel_prices.importer import import_provider
from steel_prices.migrations import apply_migrations
from steel_prices.providers import Resource, TgjuProvider
from steel_prices.sources import build_table_routes
from steel_prices.storage import PostgresSnapshotStore

TEST_DIRECTORY = Path(__file__).resolve().parent


class SourceTests(unittest.TestCase):
    def test_same_resource_from_other_sources_uses_separate_tables(self):
        tgju = TgjuProvider(Mock())
        other = SimpleNamespace(name="other", resources=(
            Resource("oil", "https://example.test", "other_oil"),
        ))
        routes = build_table_routes((tgju, other))
        self.assertEqual(routes[("tgju", "oil")], "tgju_oil")
        self.assertEqual(routes[("other", "oil")], "other_oil")
        self.assertEqual(len(routes), 6)

    def test_shared_table_is_rejected(self):
        first = SimpleNamespace(name="first", resources=(Resource("oil", "", "same"),))
        second = SimpleNamespace(name="second", resources=(Resource("oil", "", "same"),))
        with self.assertRaises(ValueError):
            build_table_routes((first, second))

    def test_failure_does_not_skip_other_resources(self):
        provider = TgjuProvider(Mock())
        provider.fetch = Mock(side_effect=[RuntimeError("offline"), {}, {}, {}, {}])
        store = Mock()
        with self.assertLogs("steel_prices.importer", level="ERROR"):
            self.assertEqual(import_provider(provider, store), 1)
        self.assertEqual(provider.fetch.call_count, 5)
        self.assertEqual(store.save.call_count, 4)

    def test_storage_routes_all_tgju_resources_and_rejects_unknown_source(self):
        connection = Mock()
        connection.transaction.side_effect = lambda: nullcontext()
        connection.execute.return_value.fetchone.return_value = (1,)
        provider = TgjuProvider(Mock())
        store = PostgresSnapshotStore(connection, build_table_routes((provider,)))
        for resource in provider.resources:
            payload = {"sample": resource.name}
            store.save(provider.name, resource.name, payload)
            query, params = connection.execute.call_args.args
            self.assertIn(f'"public"."tgju_{resource.name}"', query.as_string())
            self.assertEqual(params[0].obj, payload)
        with self.assertRaises(ValueError):
            store.save("unknown", "oil", {})
        self.assertEqual(connection.execute.call_count, 5)


class ConfigurationTests(unittest.TestCase):
    def test_password_is_literal_and_hidden_in_repr(self):
        with tempfile.TemporaryDirectory(dir=TEST_DIRECTORY) as directory:
            path = Path(directory) / ".env"
            path.write_text("DB_HOST=127.0.0.1\nDB_NAME=test\nDB_USER=test\n"
                            "DB_PASSWORD='secret${literal}@:/#'\n", encoding="utf-8")
            with patch.dict("os.environ", {}, clear=True):
                settings = DatabaseSettings.load(path)
            self.assertEqual(settings.password, "secret${literal}@:/#")
            self.assertNotIn(settings.password, repr(settings))


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(dir=TEST_DIRECTORY)
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "001_example.sql"
        self.path.write_text("SELECT 1;\n", encoding="utf-8")
        self.connection = Mock()
        self.connection.transaction.side_effect = lambda: nullcontext()
        self.connection.execute.return_value.fetchall.return_value = []

    def test_applies_new_and_skips_unchanged_migration(self):
        self.assertEqual(apply_migrations(self.connection, self.path.parent), 1)
        checksum = hashlib.sha256(b"SELECT 1;\n").hexdigest()
        self.connection.execute.return_value.fetchall.return_value = [(self.path.name, checksum)]
        self.connection.reset_mock()
        self.assertEqual(apply_migrations(self.connection, self.path.parent), 0)
        self.assertNotIn("SELECT 1;\n", [c.args[0] for c in self.connection.execute.call_args_list])

    def test_rejects_edit_of_applied_migration(self):
        self.connection.execute.return_value.fetchall.return_value = [(self.path.name, "old")]
        with self.assertRaisesRegex(ValueError, "was edited"):
            apply_migrations(self.connection, self.path.parent)

    def test_failure_exits_transaction_with_error_and_does_not_record_migration(self):
        transaction = Mock()
        transaction.__enter__ = Mock(return_value=None)
        transaction.__exit__ = Mock(return_value=False)
        self.connection.transaction.side_effect = None
        self.connection.transaction.return_value = transaction

        def execute(query, *args):
            if query == "SELECT 1;\n":
                raise psycopg.ProgrammingError("invalid migration")
            return Mock(fetchall=Mock(return_value=[]))

        self.connection.execute.side_effect = execute
        with self.assertRaises(psycopg.ProgrammingError):
            apply_migrations(self.connection, self.path.parent)
        self.assertIs(transaction.__exit__.call_args.args[0], psycopg.ProgrammingError)
        self.assertFalse(any("INSERT INTO public.schema_migrations" in call.args[0]
                             for call in self.connection.execute.call_args_list))


if __name__ == "__main__":
    unittest.main()
