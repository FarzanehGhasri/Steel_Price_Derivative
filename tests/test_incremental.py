"""Exercise first load, repeated loads, new dates, and delayed history end to end."""
import copy
import unittest
from datetime import date
from unittest.mock import Mock

from steel_prices.http import build_session
from steel_prices.importer import import_provider
from steel_prices.observations import InvalidPayload, parse_tgju_history, payload_hash
from steel_prices.providers import TgjuProvider
from steel_prices.sources import build_observation_routes
from steel_prices.storage import PostgresObservationStore

from tests.sample_data import history_sample


class MemorySnapshots:
    """Test double for persistence; never contacts PostgreSQL."""

    def __init__(self):
        self.snapshots = {}

    def save(self, provider, resource, payload):
        key = (provider, resource, payload_hash(payload))
        if key not in self.snapshots:
            self.snapshots[key] = len(self.snapshots) + 1
        return self.snapshots[key]


class MemoryObservations:
    def __init__(self):
        self.rows = {}

    def existing_dates(self, provider, resource):
        return set(self.rows.get((provider, resource), {}))

    def append(self, provider, resource, snapshot_id, observations):
        target = self.rows.setdefault((provider, resource), {})
        count = 0
        for row in observations:
            if row.observed_on not in target:
                target[row.observed_on] = row
                count += 1
        return count


class IncrementalTests(unittest.TestCase):
    def setUp(self):
        self.payload = history_sample()
        self.provider = TgjuProvider(Mock(), market_date=lambda: date(2026, 12, 1))
        self.provider.fetch = Mock(return_value=self.payload)
        self.raw = MemorySnapshots()
        self.observations = MemoryObservations()

    def collect(self):
        return import_provider(self.provider, self.raw, "oil", self.observations)

    def test_first_load_and_repeat_do_not_duplicate_or_overwrite(self):
        self.assertEqual(self.collect(), 0)
        target = self.observations.rows[("tgju", "oil")]
        self.assertEqual(len(target), 2)
        original = target[date(2026, 11, 27)].close
        self.assertEqual(self.collect(), 0)
        self.assertEqual(len(target), 2)
        self.assertEqual(len(self.raw.snapshots), 1)
        self.payload["data"][0][3] = "999"
        self.assertEqual(self.collect(), 0)
        self.assertEqual(target[date(2026, 11, 27)].close, original)
        self.assertEqual(len(self.raw.snapshots), 2)
        self.assertEqual(self.provider.fetch.call_count, 3)

    def test_new_dates_and_delayed_older_dates_are_inserted(self):
        self.collect()
        latest = copy.deepcopy(self.payload["data"][0])
        latest[6:8] = ["2026/11/28", "1405/09/07"]
        self.payload["data"].insert(0, latest)
        self.assertEqual(self.collect(), 0)
        self.assertEqual(len(self.observations.rows[("tgju", "oil")]), 3)
        delayed = copy.deepcopy(latest)
        delayed[6:8] = ["2026/11/25", "1405/09/04"]
        self.payload["data"].append(delayed)
        self.assertEqual(self.collect(), 0)
        self.assertEqual(len(self.observations.rows[("tgju", "oil")]), 4)

    def test_missing_date_parse_failure_keeps_raw_and_rolls_back_resource_batch(self):
        self.collect()
        broken = copy.deepcopy(self.payload["data"][0])
        broken[0] = "not-a-price"
        broken[6:8] = ["2026/11/28", "1405/09/07"]
        self.payload["data"].insert(0, broken)
        with self.assertLogs("steel_prices.importer", level="ERROR"):
            self.assertEqual(self.collect(), 1)
        self.assertEqual(len(self.raw.snapshots), 2)
        self.assertEqual(len(self.observations.rows[("tgju", "oil")]), 2)

    def test_all_five_resources_are_independent(self):
        self.assertEqual(import_provider(self.provider, self.raw,
                                         observations=self.observations), 0)
        self.assertEqual(len(self.observations.rows), 5)
        self.assertTrue(all(len(rows) == 2 for rows in self.observations.rows.values()))
        self.assertEqual(import_provider(self.provider, self.raw,
                                         observations=self.observations), 0)
        self.assertTrue(all(len(rows) == 2 for rows in self.observations.rows.values()))

    def test_existing_dates_are_skipped_before_price_parsing(self):
        self.payload["data"][0][0] = "changed-invalid-value"
        rows = parse_tgju_history(self.payload, {date(2026, 11, 27)})
        self.assertEqual([row.observed_on for row in rows], [date(2026, 11, 26)])

    def test_failing_resource_does_not_skip_other_sources(self):
        self.provider.fetch.side_effect = [RuntimeError("offline")] + [self.payload] * 4
        with self.assertLogs("steel_prices.importer", level="ERROR"):
            self.assertEqual(import_provider(self.provider, self.raw,
                                             observations=self.observations), 1)
        self.assertEqual(len(self.observations.rows), 4)
        self.assertNotIn(("tgju", "oil"), self.observations.rows)

    def test_current_day_is_deferred_until_the_following_day(self):
        clock = [date(2026, 11, 27)]
        self.provider.market_date = lambda: clock[0]
        self.assertEqual(self.collect(), 0)
        self.assertEqual(set(self.observations.rows[("tgju", "oil")]), {date(2026, 11, 26)})
        clock[0] = date(2026, 11, 28)
        self.assertEqual(self.collect(), 0)
        self.assertEqual(set(self.observations.rows[("tgju", "oil")]),
                         {date(2026, 11, 26), date(2026, 11, 27)})

    def test_future_market_dates_are_not_inserted(self):
        rows = parse_tgju_history(self.payload, before=date(2026, 11, 26))
        self.assertEqual(rows, ())


class BoundaryTests(unittest.TestCase):
    def test_observation_routes_match_each_source(self):
        routes = build_observation_routes((TgjuProvider(Mock()),))
        self.assertEqual(routes[("tgju", "dollar")], "tgju_dollar_observations")
        self.assertEqual(len(set(routes.values())), 5)

    def test_empty_append_does_not_open_transaction(self):
        connection = Mock()
        store = PostgresObservationStore(connection, {("tgju", "oil"): "tgju_oil_observations"})
        self.assertEqual(store.append("tgju", "oil", 1, ()), 0)
        connection.transaction.assert_not_called()

    def test_existing_dates_are_read_from_correct_table(self):
        connection = Mock()
        connection.execute.return_value.fetchall.return_value = [(date(2026, 11, 27),)]
        store = PostgresObservationStore(connection, {("tgju", "gas"): "tgju_gas_observations"})
        self.assertEqual(store.existing_dates("tgju", "gas"), {date(2026, 11, 27)})
        self.assertIn('"public"."tgju_gas_observations"',
                      connection.execute.call_args.args[0].as_string())

    def test_partial_history_is_not_reported_as_complete_backfill(self):
        payload = history_sample()
        session = Mock()
        session.get.return_value.json.return_value = payload
        provider = TgjuProvider(session)
        with self.assertRaisesRegex(InvalidPayload, "pagination"):
            provider.fetch(provider.resources[0])
        payload["recordsTotal"] = payload["recordsFiltered"] = len(payload["data"])
        self.assertEqual(provider.fetch(provider.resources[0]), payload)

    def test_retry_policy_only_retries_get_and_identifies_collector(self):
        with build_session() as session:
            retries = session.get_adapter("https://").max_retries
            self.assertEqual(retries.total, 3)
            self.assertEqual(retries.allowed_methods, {"GET"})
            self.assertIn(429, retries.status_forcelist)
            self.assertIn(503, retries.status_forcelist)
            self.assertTrue(retries.respect_retry_after_header)
            self.assertEqual(session.headers["User-Agent"], "steel-price-collector/0.1")


if __name__ == "__main__":
    unittest.main()
