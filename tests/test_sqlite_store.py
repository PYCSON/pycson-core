"""Tests for the SQLite evidence store (pycson.repository.sqlite_store)."""

from __future__ import annotations

import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

from pycson.connectors.steam.priceoverview import (
    SteamPriceOverviewRequest,
    execute_priceoverview,
)
from pycson.connectors.steam.result_types import (
    CompletedHttpResponse,
    FailureCode,
    FailureResult,
    FailureStage,
    FieldNormalizationDiagnostic,
    NormalizationState,
    SteamQuoteSuccess,
)
from pycson.contracts import (
    AnalysisRun,
    AnalysisRunStatus,
    AuthMode,
    ItemIdentity,
    Observation,
    Provenance,
    QuoteObservation,
    RawPayloadRef,
    RetentionState,
)
from pycson.repository.sqlite_store import (
    STORE_SCHEMA_VERSION,
    DuplicateRecordError,
    RepositoryError,
    SchemaVersionError,
    SqliteObservationStore,
    StoredDiagnostic,
)

UTC = timezone.utc
T0 = datetime(2026, 12, 1, 8, 30, 0, 123456, tzinfo=UTC)
ITEM = "AK-47 | Redline (Field-Tested)"

VALID_DIAGNOSTICS = (
    FieldNormalizationDiagnostic("lowest_price", NormalizationState.VALID, raw_text="$1.25", raw_json_type="string"),
    FieldNormalizationDiagnostic("median_price", NormalizationState.ABSENT, code="FIELD_ABSENT"),
    FieldNormalizationDiagnostic(
        "volume", NormalizationState.UNPARSEABLE, code="VOLUME_GRAMMAR_MISMATCH",
        raw_text="1,234", raw_json_type="string",
    ),
)


def make_quote(observation_id="obs-1", *, observed_at=T0, item=ITEM, currency="USD",
               lowest=Decimal("1.25"), median=Decimal("1.30"), volume=82,
               raw_payload_ref=None, source_item_id=None):
    return QuoteObservation(
        observation=Observation(
            observation_id=observation_id,
            source="steam",
            observed_at=observed_at,
            provenance=Provenance(
                connector_name="steam", connector_version="1",
                endpoint_id="steam.market.priceoverview", parser_version="1",
                normalizer_version="1", auth_mode=AuthMode.ANONYMOUS,
                request_identity_hash="ab" * 32, raw_payload_ref=raw_payload_ref,
            ),
        ),
        identity=ItemIdentity(canonical_item_key=item, source_item_name=item,
                              source_item_id=source_item_id),
        currency=currency,
        lowest_listing_price=lowest,
        median_price=median,
        reported_volume=volume,
    )


def make_failure(**overrides):
    values = dict(
        stage=FailureStage.RESPONSE_NORMALIZATION_FAILURE,
        code=FailureCode.PRICE_PARSE_ERROR,
        endpoint_id="steam.market.priceoverview",
        request_identity_hash="cd" * 32,
        attempt_count=1,
        http_status=200,
        response_received_at=T0,
        occurred_at=T0 + timedelta(milliseconds=5),
        safe_message=None,
        normalization_diagnostics=VALID_DIAGNOSTICS,
    )
    values.update(overrides)
    return FailureResult(**values)


def make_run(run_id="run-1", *, inputs=("obs-1",), status=AnalysisRunStatus.SUCCEEDED,
             finished_at=T0 + timedelta(seconds=2), outputs=()):
    return AnalysisRun(
        run_id=run_id, started_at=T0, finished_at=finished_at, status=status,
        git_commit="e0f6b5e", config_hash="ef" * 32,
        connector_versions={"steam": "1"}, parser_versions={"steam": "1"},
        normalizer_versions={"steam": "1"}, engine_version="tradeup-1",
        input_observation_ids=inputs, output_decision_ids=outputs,
    )


class StoreTestCase(unittest.TestCase):
    def setUp(self):
        self.store = SqliteObservationStore(":memory:")
        self.addCleanup(self.store.close)
        self.sql = self.store._connection  # raw SQL access for constraint tests


class RoundTripTests(StoreTestCase):
    def test_quote_round_trips_exactly(self):
        quote = make_quote()
        self.store.save_quote_success(quote, VALID_DIAGNOSTICS)
        self.assertEqual(self.store.get_quote("obs-1"), quote)
        self.assertIsNone(self.store.get_quote("missing"))

    def test_money_is_exact_decimal_and_keeps_its_scale(self):
        for text in ("0.10", "1.30", "12345678901234567890.12", "0", "1E+2"):
            with self.subTest(text=text):
                store = SqliteObservationStore(":memory:")
                self.addCleanup(store.close)
                store.save_quote_success(make_quote(lowest=Decimal(text)), ())
                loaded = store.get_quote("obs-1").lowest_listing_price
                self.assertIsInstance(loaded, Decimal)
                self.assertEqual(str(loaded), text)

    def test_missing_facts_stay_none_and_are_never_zero(self):
        quote = make_quote(lowest=None, volume=None)
        self.store.save_quote_success(quote, ())
        loaded = self.store.get_quote("obs-1")
        self.assertIsNone(loaded.lowest_listing_price)
        self.assertIsNone(loaded.reported_volume)
        row = self.sql.execute(
            "SELECT lowest_listing_price, reported_volume FROM quote_observations"
        ).fetchone()
        self.assertEqual(tuple(row), (None, None))

    def test_timestamp_keeps_microseconds_and_utc(self):
        self.store.save_quote_success(make_quote(), ())
        loaded = self.store.get_quote("obs-1").observation.observed_at
        self.assertEqual(loaded, T0)
        self.assertEqual(loaded.utcoffset(), timedelta(0))
        stored = self.sql.execute("SELECT observed_at FROM quote_observations").fetchone()[0]
        self.assertEqual(stored, "2026-12-01T08:30:00.123456+00:00")

    def test_volume_beyond_64_bits_and_beyond_the_int_str_limit(self):
        for volume in (2**63, 10**40 + 7, 10**5000 + 123456789, 10**18 - 1, 10**18, 10**36):
            with self.subTest(digits=volume.bit_length()):
                store = SqliteObservationStore(":memory:")
                self.addCleanup(store.close)
                store.save_quote_success(make_quote(volume=volume), ())
                self.assertTrue(store.get_quote("obs-1").reported_volume == volume)

    def test_raw_payload_ref_and_source_item_id_round_trip(self):
        ref = RawPayloadRef("raw-9", "0f" * 32, RetentionState.DELETED)
        quote = make_quote(raw_payload_ref=ref, source_item_id="176000001")
        self.store.save_quote_success(quote, ())
        self.assertEqual(self.store.get_quote("obs-1"), quote)

    def test_item_names_are_data_not_sql(self):
        hostile = "x'); DROP TABLE quote_observations; --"
        star = "★ Karambit | Doppler (Factory New)"
        self.store.save_quote_success(make_quote("a", item=hostile), ())
        self.store.save_quote_success(make_quote("b", item=star), ())
        self.assertEqual(self.store.get_quote("a").identity.canonical_item_key, hostile)
        latest = self.store.latest_quote(source="steam", canonical_item_key=star, currency="USD")
        self.assertEqual(latest.observation.observation_id, "b")
        self.assertEqual(self.store.counts()["quote_observations"], 2)


class EvidenceUnitTests(StoreTestCase):
    def test_diagnostics_are_stored_in_order_and_keep_absent_distinct_from_unparseable(self):
        self.store.save_quote_success(make_quote(), VALID_DIAGNOSTICS)
        self.assertEqual(
            self.store.diagnostics_for_observation("obs-1"),
            (
                StoredDiagnostic("lowest_price", "VALID", None, "$1.25", "string"),
                StoredDiagnostic("median_price", "ABSENT", "FIELD_ABSENT", None, None),
                StoredDiagnostic("volume", "UNPARSEABLE", "VOLUME_GRAMMAR_MISMATCH", "1,234", "string"),
            ),
        )

    def test_observation_is_not_stored_when_its_diagnostics_cannot_be(self):
        bad = (
            VALID_DIAGNOSTICS[0],
            SimpleNamespace(field_name="volume", state="GUESSED", code=None,
                            raw_text=None, raw_json_type=None),
        )
        with self.assertRaises(RepositoryError):
            self.store.save_quote_success(make_quote(), bad)
        self.assertEqual(self.store.counts()["quote_observations"], 0)
        self.assertEqual(self.store.counts()["normalization_diagnostics"], 0)

    def test_database_level_failure_rolls_back_the_whole_unit(self):
        # Force the diagnostics insert itself to fail inside SQLite.
        self.sql.execute(
            "CREATE TRIGGER fail_diag BEFORE INSERT ON normalization_diagnostics "
            "BEGIN SELECT RAISE(ABORT, 'disk full (simulated)'); END"
        )
        with self.assertRaises(RepositoryError):
            self.store.save_quote_success(make_quote(), VALID_DIAGNOSTICS)
        self.assertEqual(self.store.counts()["quote_observations"], 0)
        self.assertFalse(self.sql.in_transaction)

    def test_failure_is_persisted_with_diagnostics_and_without_an_observation(self):
        failure = make_failure()
        self.store.save_fetch_failure(failure_id="fail-1", source="steam", failure=failure)
        (stored,) = self.store.failures()
        self.assertEqual(stored.failure_id, "fail-1")
        self.assertEqual(stored.stage, "RESPONSE_NORMALIZATION_FAILURE")
        self.assertEqual(stored.code, "PRICE_PARSE_ERROR")
        self.assertEqual(stored.occurred_at, failure.occurred_at)
        self.assertEqual(stored.response_received_at, T0)
        self.assertEqual(len(stored.diagnostics), 3)
        self.assertEqual(self.store.counts()["quote_observations"], 0)

    def test_pre_request_failure_has_no_hash_no_status_and_no_diagnostics(self):
        failure = make_failure(
            stage=FailureStage.PRE_REQUEST_FAILURE, code=FailureCode.INVALID_REQUEST_INPUT,
            request_identity_hash=None, attempt_count=0, http_status=None,
            response_received_at=None, normalization_diagnostics=None,
        )
        self.store.save_fetch_failure(failure_id="fail-2", source="steam", failure=failure)
        (stored,) = self.store.failures()
        self.assertIsNone(stored.request_identity_hash)
        self.assertIsNone(stored.http_status)
        self.assertIsNone(stored.response_received_at)
        self.assertEqual(stored.diagnostics, ())

    def test_duplicate_identifiers_are_rejected_and_the_original_is_kept(self):
        original = make_quote()
        self.store.save_quote_success(original, ())
        with self.assertRaises(DuplicateRecordError):
            self.store.save_quote_success(make_quote(lowest=Decimal("9.99")), ())
        self.assertEqual(self.store.get_quote("obs-1"), original)
        self.store.save_fetch_failure(failure_id="f", source="steam", failure=make_failure())
        with self.assertRaises(DuplicateRecordError):
            self.store.save_fetch_failure(failure_id="f", source="steam", failure=make_failure())


class AppendOnlyTests(StoreTestCase):
    def setUp(self):
        super().setUp()
        self.store.save_quote_success(make_quote(), VALID_DIAGNOSTICS)
        self.store.save_fetch_failure(failure_id="fail-1", source="steam", failure=make_failure())
        self.store.save_analysis_run(make_run(outputs=("decision-1",)))

    def test_update_and_delete_are_rejected_by_the_database_itself(self):
        statements = {
            "quote_observations": "lowest_listing_price = '0.01'",
            "normalization_diagnostics": "state = 'VALID'",
            "fetch_failures": "code = 'HTTP_429'",
            "analysis_runs": "status = 'FAILED'",
            "analysis_run_inputs": "position = 5",
            "analysis_run_outputs": "decision_id = 'other'",
        }
        for table, assignment in statements.items():
            with self.subTest(table=table, action="UPDATE"):
                with self.assertRaisesRegex(sqlite3.IntegrityError, "append-only"):
                    self.sql.execute(f"UPDATE {table} SET {assignment}")
            with self.subTest(table=table, action="DELETE"):
                with self.assertRaisesRegex(sqlite3.IntegrityError, "append-only"):
                    self.sql.execute(f"DELETE FROM {table}")
        self.assertEqual(
            self.store.counts(),
            {
                "quote_observations": 1, "normalization_diagnostics": 6, "fetch_failures": 1,
                "analysis_runs": 1, "analysis_run_inputs": 1, "analysis_run_outputs": 1,
            },
        )

    def test_insert_or_replace_cannot_overwrite_evidence(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.sql.execute(
                "INSERT OR REPLACE INTO analysis_run_outputs (run_id, position, decision_id) "
                "VALUES ('run-1', 0, 'tampered')"
            )
        self.assertEqual(self.store.get_analysis_run("run-1").output_decision_ids, ("decision-1",))


class DatabaseConstraintTests(StoreTestCase):
    """Rows that bypass the Python API are still held to the contract."""

    def insert_quote(self, **overrides):
        values = {
            "observation_id": "raw-1", "source": "steam",
            "observed_at": "2026-12-01T08:30:00.000000+00:00", "schema_version": "1",
            "canonical_item_key": ITEM, "source_item_name": ITEM, "currency": "USD",
            "lowest_listing_price": "1.25", "median_price": None,
            "connector_name": "steam", "connector_version": "1", "endpoint_id": "e",
            "parser_version": "1", "normalizer_version": "1", "auth_mode": "ANONYMOUS",
            "request_identity_hash": "ab" * 32,
        }
        values.update(overrides)
        columns = ", ".join(values)
        marks = ", ".join("?" for _ in values)
        self.sql.execute(
            f"INSERT INTO quote_observations ({columns}) VALUES ({marks})", tuple(values.values())
        )

    def test_a_quote_needs_at_least_one_price(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.insert_quote(lowest_listing_price=None, median_price=None)

    def test_currency_and_hash_shapes_are_checked(self):
        for overrides in ({"currency": "US"}, {"request_identity_hash": "abc"}):
            with self.subTest(overrides=overrides):
                with self.assertRaises(sqlite3.IntegrityError):
                    self.insert_quote(**overrides)

    def test_a_diagnostic_belongs_to_exactly_one_owner(self):
        self.insert_quote()
        for owners in ((None, None), ("raw-1", "no-such-failure")):
            with self.subTest(owners=owners):
                with self.assertRaises(sqlite3.IntegrityError):
                    self.sql.execute(
                        "INSERT INTO normalization_diagnostics "
                        "(observation_id, failure_id, position, field_name, state) "
                        "VALUES (?, ?, 0, 'volume', 'VALID')",
                        owners,
                    )

    def test_a_stored_row_that_breaks_the_contract_is_reported_not_returned(self):
        self.insert_quote(lowest_listing_price="-5.00")
        with self.assertRaisesRegex(RepositoryError, "no longer satisfies its contract"):
            self.store.get_quote("raw-1")
        self.insert_quote(observation_id="raw-2", lowest_listing_price="not a number")
        with self.assertRaises(RepositoryError):
            self.store.get_quote("raw-2")


class QueryTests(StoreTestCase):
    def test_latest_quote_is_per_item_and_currency(self):
        later = T0 + timedelta(hours=1)
        self.store.save_quote_success(make_quote("usd-old", observed_at=T0), ())
        self.store.save_quote_success(make_quote("usd-new", observed_at=later), ())
        self.store.save_quote_success(
            make_quote("cny", observed_at=T0, currency="CNY", lowest=Decimal("9.00")), ()
        )
        self.store.save_quote_success(make_quote("other", item="M4A4 | Asiimov (Field-Tested)"), ())

        def latest(currency, item=ITEM):
            found = self.store.latest_quote(source="steam", canonical_item_key=item, currency=currency)
            return None if found is None else found.observation.observation_id

        self.assertEqual(latest("USD"), "usd-new")
        self.assertEqual(latest("CNY"), "cny")
        self.assertIsNone(latest("EUR"))
        self.assertIsNone(latest("USD", item="unknown item"))
        self.assertEqual(self.sql.execute("SELECT COUNT(*) FROM latest_quotes").fetchone()[0], 3)

    def test_latest_follows_observation_time_not_insertion_order(self):
        self.store.save_quote_success(make_quote("new", observed_at=T0 + timedelta(days=1)), ())
        self.store.save_quote_success(make_quote("backfilled", observed_at=T0), ())
        latest = self.store.latest_quote(source="steam", canonical_item_key=ITEM, currency="USD")
        self.assertEqual(latest.observation.observation_id, "new")

    def test_equal_timestamps_resolve_to_the_last_inserted(self):
        self.store.save_quote_success(make_quote("first"), ())
        self.store.save_quote_success(make_quote("second"), ())
        latest = self.store.latest_quote(source="steam", canonical_item_key=ITEM, currency="USD")
        self.assertEqual(latest.observation.observation_id, "second")

    def test_history_is_oldest_first(self):
        for index, offset in enumerate((3, 1, 2)):
            self.store.save_quote_success(
                make_quote(f"obs-{index}", observed_at=T0 + timedelta(hours=offset)), ()
            )
        history = self.store.quote_history(source="steam", canonical_item_key=ITEM, currency="USD")
        self.assertEqual([q.observation.observation_id for q in history], ["obs-1", "obs-2", "obs-0"])


class AnalysisRunTests(StoreTestCase):
    def test_run_round_trips_with_ordered_inputs(self):
        for name in ("b", "a", "c"):
            self.store.save_quote_success(make_quote(name), ())
        run = make_run(inputs=("b", "a", "c"), outputs=("d-1", "d-2"))
        self.store.save_analysis_run(run)
        self.assertEqual(self.store.get_analysis_run("run-1"), run)
        self.assertIsNone(self.store.get_analysis_run("missing"))

    def test_a_run_cannot_reference_an_observation_that_is_not_stored(self):
        with self.assertRaisesRegex(RepositoryError, "FOREIGN KEY"):
            self.store.save_analysis_run(make_run(inputs=("ghost",)))
        self.assertEqual(self.store.counts()["analysis_runs"], 0)

    def test_only_finished_runs_are_persisted(self):
        self.store.save_quote_success(make_quote(), ())
        running = make_run(status=AnalysisRunStatus.RUNNING, finished_at=None)
        with self.assertRaisesRegex(RepositoryError, "only finished runs"):
            self.store.save_analysis_run(running)
        failed = make_run("run-failed", status=AnalysisRunStatus.FAILED, inputs=())
        self.store.save_analysis_run(failed)
        self.assertEqual(self.store.get_analysis_run("run-failed"), failed)

    def test_duplicate_run_id_is_rejected(self):
        self.store.save_quote_success(make_quote(), ())
        self.store.save_analysis_run(make_run())
        with self.assertRaises(DuplicateRecordError):
            self.store.save_analysis_run(make_run())


class SecretBoundaryTests(StoreTestCase):
    def test_free_text_naming_a_credential_is_refused_and_nothing_is_written(self):
        # Built by concatenation so this file itself passes the secret scanner.
        samples = ("Coo" + "kie: a=b", "Authori" + "zation header rejected", "steamLogin" + "Secure=1",
                   "bad to" + "ken", "session" + "id mismatch")
        for index, text in enumerate(samples):
            with self.subTest(text=text):
                with self.assertRaisesRegex(RepositoryError, "authentication material"):
                    self.store.save_fetch_failure(
                        failure_id=f"f-{index}", source="steam",
                        failure=make_failure(safe_message=text),
                    )
                leaky = (FieldNormalizationDiagnostic(
                    "lowest_price", NormalizationState.UNPARSEABLE, code="PRICE_GRAMMAR_MISMATCH",
                    raw_text=text, raw_json_type="string"),)
                with self.assertRaisesRegex(RepositoryError, "authentication material"):
                    self.store.save_quote_success(make_quote(f"o-{index}"), leaky)
        self.assertEqual(sum(self.store.counts().values()), 0)

    def test_ordinary_messages_are_stored(self):
        failure = make_failure(safe_message="Steam HTTP request or complete body read failed.")
        self.store.save_fetch_failure(failure_id="f", source="steam", failure=failure)
        self.assertEqual(self.store.failures()[0].safe_message, failure.safe_message)

    def test_no_column_exists_for_headers_or_payload_bodies(self):
        columns = {
            row[1].lower()
            for table in ("quote_observations", "fetch_failures", "normalization_diagnostics")
            for row in self.sql.execute(f"PRAGMA table_info({table})")
        }
        for forbidden in ("headers", "body", "payload", "url", "request"):
            with self.subTest(forbidden=forbidden):
                self.assertFalse(any(name == forbidden for name in columns))


class InputValidationTests(StoreTestCase):
    def test_non_finite_money_is_refused(self):
        quote = make_quote()
        object.__setattr__(quote, "median_price", Decimal("Infinity"))
        with self.assertRaisesRegex(RepositoryError, "finite Decimal"):
            self.store.save_quote_success(quote, ())
        self.assertEqual(self.store.counts()["quote_observations"], 0)

    def test_failure_timestamps_must_be_aware_utc(self):
        naive = datetime(2026, 12, 1, 8, 30)
        plus_eight = datetime(2026, 12, 1, 16, 30, tzinfo=timezone(timedelta(hours=8)))
        for bad in (naive, plus_eight):
            with self.subTest(bad=bad):
                with self.assertRaisesRegex(RepositoryError, "timezone-aware UTC"):
                    self.store.save_fetch_failure(
                        failure_id="f", source="steam", failure=make_failure(occurred_at=bad)
                    )

    def test_wrong_types_are_refused(self):
        with self.assertRaises(RepositoryError):
            self.store.save_quote_success("not an observation", ())
        with self.assertRaises(RepositoryError):
            self.store.save_analysis_run("not a run")
        with self.assertRaises(RepositoryError):
            self.store.save_fetch_failure(failure_id="", source="steam", failure=make_failure())


class FileAndSchemaTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "evidence.sqlite3"

    def test_data_survives_reopening_the_file(self):
        quote = make_quote()
        with SqliteObservationStore(self.path) as store:
            store.save_quote_success(quote, VALID_DIAGNOSTICS)
        with SqliteObservationStore(self.path) as store:
            self.assertEqual(store.get_quote("obs-1"), quote)
            self.assertEqual(len(store.diagnostics_for_observation("obs-1")), 3)

    def test_a_different_schema_version_is_refused_without_migration(self):
        SqliteObservationStore(self.path).close()
        raw = sqlite3.connect(self.path)
        raw.execute("UPDATE schema_meta SET value = '999'")
        raw.commit()
        raw.close()
        with self.assertRaisesRegex(SchemaVersionError, "no automatic migration"):
            SqliteObservationStore(self.path)

    def test_a_foreign_database_is_refused(self):
        raw = sqlite3.connect(self.path)
        raw.execute("CREATE TABLE something_else (x)")
        raw.commit()
        raw.close()
        with self.assertRaises(SchemaVersionError):
            SqliteObservationStore(self.path)

    def test_missing_directory_is_an_error_not_a_silent_mkdir(self):
        target = self.path.parent / "not-created" / "evidence.sqlite3"
        with self.assertRaisesRegex(RepositoryError, "cannot open the database"):
            SqliteObservationStore(target)
        self.assertFalse(target.parent.exists())

    def test_schema_version_is_recorded(self):
        with SqliteObservationStore(self.path) as store:
            value = store._connection.execute(
                "SELECT value FROM schema_meta WHERE key = 'schema_version'"
            ).fetchone()[0]
        self.assertEqual(value, STORE_SCHEMA_VERSION)


class ConnectorIntegrationTests(StoreTestCase):
    """The real connector's result envelopes go straight into the store."""

    class Transport:
        def __init__(self, body: bytes):
            self.body = body

        def request(self, request, timeout_seconds):
            return CompletedHttpResponse(
                200, (("Content-Type", "application/json; charset=utf-8"),), self.body
            )

    def fetch(self, body: bytes, observation_id="live-1"):
        return execute_priceoverview(
            SteamPriceOverviewRequest("730", "23", ITEM, ITEM),
            transport=self.Transport(body),
            clock=lambda: T0,
            id_factory=lambda: observation_id,
        )

    def test_success_envelope_is_stored_and_read_back_identically(self):
        body = '{"success":true,"lowest_price":"¥ 88.50","volume":"1,204"}'.encode()
        result = self.fetch(body)
        self.assertIsInstance(result, SteamQuoteSuccess)
        self.store.save_quote_success(result.observation, result.normalization_diagnostics)
        self.assertEqual(self.store.get_quote("live-1"), result.observation)
        states = [d.state for d in self.store.diagnostics_for_observation("live-1")]
        self.assertEqual(states, ["VALID", "ABSENT", "UNPARSEABLE"])

    def test_failure_envelope_is_stored_with_its_diagnostics(self):
        body = '{"success":true,"lowest_price":"88.50 yuan"}'.encode()
        result = self.fetch(body)
        self.assertIsInstance(result, FailureResult)
        self.store.save_fetch_failure(failure_id="fail-live", source="steam", failure=result)
        (stored,) = self.store.failures()
        self.assertEqual(stored.code, "PRICE_PARSE_ERROR")
        self.assertEqual(stored.diagnostics[0].raw_text, "88.50 yuan")
        self.assertEqual(stored.diagnostics[0].state, "UNPARSEABLE")


if __name__ == "__main__":
    unittest.main()
