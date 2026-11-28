"""Regression coverage based on the user's real TGJU oil response excerpt."""
import copy
import io
import unittest
from contextlib import nullcontext, redirect_stdout
from datetime import date
from decimal import Decimal
from unittest.mock import Mock

from steel_prices.__main__ import main
from steel_prices.locking import collection_lock
from steel_prices.observations import InvalidPayload, parse_tgju_history, payload_hash
from steel_prices.providers import TgjuProvider
from steel_prices.storage import PostgresObservationStore, PostgresSnapshotStore

from tests.sample_data import history_sample


class OilParserTests(unittest.TestCase):
    def setUp(self):
        self.payload = history_sample()

    def test_actual_column_mapping_and_decimal_precision(self):
        row = parse_tgju_history(self.payload)[0]
        self.assertEqual(row.observed_on, date(2026, 11, 27))
        self.assertEqual(row.jalali_date, "1405/09/06")
        self.assertEqual((row.open, row.low, row.high, row.close),
                         tuple(map(Decimal, ("84.87", "82.6149", "86.47", "83.3419"))))
        self.assertTrue(row.ohlc_valid)

    def test_grouped_prices_and_negative_prices(self):
        self.payload["data"][0][:4] = ["1,234.50", "1,200", "1,300", "1,250"]
        self.assertEqual(parse_tgju_history(self.payload)[0].open, Decimal("1234.50"))
        self.payload["data"][0][:4] = ["-4", "-5", "-2", "-3"]
        self.assertTrue(parse_tgju_history(self.payload)[0].ohlc_valid)

    def test_missing_and_inconsistent_prices_are_flagged(self):
        self.payload["data"][0][0] = "-"
        self.assertFalse(parse_tgju_history(self.payload)[0].ohlc_valid)
        self.payload["data"][0][0] = "1000"
        self.assertFalse(parse_tgju_history(self.payload)[0].ohlc_valid)

    def test_error_envelope_empty_data_and_wrong_shape_are_rejected(self):
        for payload in ({"error": "blocked"}, {"data": []}, {"data": [["x"]]}):
            with self.subTest(payload=payload), self.assertRaises(InvalidPayload):
                parse_tgju_history(payload)

    def test_invalid_dates_duplicates_and_nonfinite_values_are_rejected(self):
        for column, value in ((6, "2026/02/30"), (0, "NaN"), (0, "Infinity"),
                              (0, "<b>4</b>"), (0, "1,2"), (7, "x/y/z")):
            payload = copy.deepcopy(self.payload)
            payload["data"][0][column] = value
            with self.subTest(value=value), self.assertRaises(InvalidPayload):
                parse_tgju_history(payload)
        self.payload["data"].append(self.payload["data"][0])
        with self.assertRaises(InvalidPayload):
            parse_tgju_history(self.payload)

    def test_hash_ignores_object_key_order_but_preserves_row_order(self):
        self.assertEqual(payload_hash({"a": 1, "b": 2}), payload_hash({"b": 2, "a": 1}))
        self.assertNotEqual(payload_hash([1, 2]), payload_hash([2, 1]))

    def test_cli_only_exposes_api_collection_and_migrations(self):
        output = io.StringIO()
        with redirect_stdout(output), self.assertRaises(SystemExit) as result:
            main(["--help"])
        self.assertEqual(result.exception.code, 0)
        self.assertIn("{migrate,import,opening}", output.getvalue())
        self.assertNotIn("--file", output.getvalue())


class ProviderValidationTests(unittest.TestCase):
    def test_rejects_json_error_with_http_success(self):
        session = Mock()
        session.get.return_value.json.return_value = {"error": "blocked"}
        provider = TgjuProvider(session)
        with self.assertRaises(InvalidPayload):
            provider.fetch(provider.resources[0])

    def test_rejects_non_json_response(self):
        session = Mock()
        session.get.return_value.json.side_effect = ValueError("html")
        provider = TgjuProvider(session)
        with self.assertRaises(InvalidPayload):
            provider.fetch(provider.resources[0])


class PersistenceTests(unittest.TestCase):
    def test_raw_save_reuses_id_and_updates_last_seen_on_conflict(self):
        connection = Mock()
        connection.transaction.side_effect = lambda: nullcontext()
        connection.execute.return_value.fetchone.return_value = (23,)
        store = PostgresSnapshotStore(connection, {("tgju", "oil"): "tgju_oil"})
        self.assertEqual(store.save("tgju", "oil", {"x": 1}), 23)
        query, params = connection.execute.call_args.args
        self.assertIn("ON CONFLICT (payload_sha256) DO UPDATE", query.as_string())
        self.assertIn("last_seen_at = now()", query.as_string())
        self.assertEqual(params[1], payload_hash({"x": 1}))

    def test_observation_insert_links_snapshot_and_never_overwrites_existing_dates(self):
        connection = Mock()
        connection.transaction.side_effect = lambda: nullcontext()
        payload = history_sample()
        cursor = Mock()
        cursor.rowcount = 2
        connection.cursor.return_value.__enter__ = Mock(return_value=cursor)
        connection.cursor.return_value.__exit__ = Mock(return_value=False)
        store = PostgresObservationStore(connection, {("tgju", "oil"): "tgju_oil_observations"})
        self.assertEqual(store.append("tgju", "oil", 23, parse_tgju_history(payload)), 2)
        query, rows = cursor.executemany.call_args.args
        self.assertIn("ON CONFLICT (observed_on) DO NOTHING", query.as_string())
        self.assertNotIn("UPDATE", query.as_string())
        self.assertEqual([row[-1] for row in rows], [23, 23])


class CollectionLockTests(unittest.TestCase):
    def test_overlap_is_rejected(self):
        connection = Mock()
        connection.execute.return_value.fetchone.return_value = (False,)
        with self.assertRaisesRegex(ValueError, "already running"):
            with collection_lock(connection):
                self.fail("Lock must reject overlap")
        self.assertEqual(connection.execute.call_count, 1)

    def test_lock_is_released_after_error(self):
        connection = Mock()
        connection.execute.return_value.fetchone.return_value = (True,)
        with self.assertRaises(RuntimeError):
            with collection_lock(connection):
                raise RuntimeError("failure")
        self.assertIn("pg_advisory_unlock", connection.execute.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
