"""Standard-library contract tests for pycson.contracts (R1 V1)."""

from __future__ import annotations

import inspect
import unittest
from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from pycson.contracts import (
    Actionability, AnalysisRun, AnalysisRunStatus, AuthMode, FreshnessPolicy,
    FreshnessStatus, ItemIdentity, MarketDepthObservation, Observation,
    Provenance, QuoteObservation, RawPayloadRef, RetentionState,
    assess_freshness, compute_request_identity_hash,
)

UTC = timezone.utc


def make_raw_payload_ref(**overrides):
    values = dict(raw_payload_id="raw-0001", content_sha256="a" * 64,
                  retention_state=RetentionState.PERSISTED)
    values.update(overrides)
    return RawPayloadRef(**values)


def make_provenance(**overrides):
    values = dict(connector_name="steam", connector_version="0.0.0",
                  endpoint_id="steam_priceoverview_v1", parser_version="0.0.0",
                  normalizer_version="0.0.0", auth_mode=AuthMode.ANONYMOUS,
                  request_identity_hash="b" * 64, raw_payload_ref=None)
    values.update(overrides)
    return Provenance(**values)


def make_observation(**overrides):
    values = dict(observation_id="obs-0001", source="steam",
                  observed_at=datetime(2026, 9, 21, 12, tzinfo=UTC),
                  provenance=make_provenance())
    values.update(overrides)
    return Observation(**values)


def make_identity(**overrides):
    values = dict(canonical_item_key="AK-47 | Redline (Field-Tested)",
                  source_item_name="AK-47 | Redline (Field-Tested)",
                  source_item_id=None)
    values.update(overrides)
    return ItemIdentity(**values)


def make_quote(**overrides):
    values = dict(observation=make_observation(), identity=make_identity(),
                  currency="USD", lowest_listing_price=Decimal("12.34"),
                  median_price=Decimal("13.00"), reported_volume=100)
    values.update(overrides)
    return QuoteObservation(**values)


def make_depth(**overrides):
    values = dict(observation=make_observation(), identity=make_identity(),
                  currency="USD", best_bid=Decimal("10.00"),
                  best_ask=Decimal("10.50"), listing_count=5, sample_size=5)
    values.update(overrides)
    return MarketDepthObservation(**values)


def make_analysis_run(**overrides):
    values = dict(
        run_id="run-0001", started_at=datetime(2026, 9, 21, 12, tzinfo=UTC),
        status=AnalysisRunStatus.RUNNING,
        git_commit="f69c80d01acb0875abe22346bfbe65b15bfc808d",
        config_hash="c" * 64, connector_versions={"steam": "0.0.0"},
        parser_versions={"steam": "0.0.0"},
        normalizer_versions={"steam": "0.0.0"}, engine_version="0.0.0",
        input_observation_ids=("obs-0001",))
    values.update(overrides)
    return AnalysisRun(**values)


class ContractTests(unittest.TestCase):
    def test_observation_valid_construction(self):
        self.assertEqual(make_observation().schema_version, "1")

    def test_datetime_requires_awareness_and_zero_utc_offset(self):
        with self.assertRaises(ValueError):
            make_observation(observed_at=datetime(2026, 9, 21, 12))
        with self.assertRaises(ValueError):
            make_observation(observed_at=datetime(
                2026, 9, 21, 12, tzinfo=timezone(timedelta(hours=8))))

    def test_observation_rejects_invalid_fields(self):
        for field, value in (("observation_id", ""), ("source", "  "),
                             ("provenance", "not-a-provenance")):
            with self.subTest(field=field), self.assertRaises(ValueError):
                make_observation(**{field: value})

    def test_observation_is_immutable(self):
        observation = make_observation()
        with self.assertRaises(FrozenInstanceError):
            observation.source = "buff"  # type: ignore[misc]

    def test_item_identity_optional_id_and_distinct_key(self):
        self.assertIsNone(make_identity().source_item_id)
        self.assertEqual(make_identity(source_item_id="12345").source_item_id, "12345")
        identity = make_identity(canonical_item_key="cs2:ak47_redline_ft")
        self.assertNotEqual(identity.canonical_item_key, identity.source_item_name)

    def test_provenance_validation(self):
        for field in ("connector_name", "connector_version", "endpoint_id",
                      "parser_version", "normalizer_version"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                make_provenance(**{field: ""})
        with self.assertRaises(ValueError):
            make_provenance(auth_mode="ANONYMOUS")
        for bad_hash in ("B" * 64, "a" * 63, "a" * 65, "z" * 64, "",
                         "a" * 64 + "\n"):
            with self.subTest(bad_hash=bad_hash), self.assertRaises(ValueError):
                make_provenance(request_identity_hash=bad_hash)
        with self.assertRaises(ValueError):
            make_provenance(raw_payload_ref="not-a-ref")

    def test_raw_payload_ref_validation(self):
        self.assertIsInstance(make_raw_payload_ref(), RawPayloadRef)
        for overrides in ({"raw_payload_id": ""}, {"content_sha256": "A" * 64},
                          {"content_sha256": "a" * 64 + "\n"},
                          {"retention_state": "PERSISTED"}):
            with self.subTest(overrides=overrides), self.assertRaises(ValueError):
                make_raw_payload_ref(**overrides)

    def test_quote_validation(self):
        make_quote(median_price=None)
        make_quote(lowest_listing_price=None)
        for overrides in (
            {"lowest_listing_price": None, "median_price": None},
            {"lowest_listing_price": Decimal("-1")}, {"reported_volume": -1},
        ):
            with self.subTest(overrides=overrides), self.assertRaises(ValueError):
                make_quote(**overrides)
        for currency in ("usd", "US", "USDD", "123", "", "USD\n"):
            with self.subTest(currency=currency), self.assertRaises(ValueError):
                make_quote(currency=currency)

    def test_market_depth_validation(self):
        with self.assertRaises(ValueError):
            make_depth(best_bid=None, best_ask=None, listing_count=None, sample_size=None)
        for field in ("best_bid", "best_ask"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                make_depth(**{field: Decimal("-1")})
        for field in ("listing_count", "sample_size"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                make_depth(**{field: -1})

    def test_crossed_book_locked_behavior_is_unchanged(self):
        depth = make_depth(best_bid=Decimal("101"), best_ask=Decimal("100"))
        self.assertGreater(depth.best_bid, depth.best_ask)

    def test_request_identity_hash_is_deterministic(self):
        first = compute_request_identity_hash(
            {"endpoint_id": "steam_priceoverview_v1", "currency": "USD", "appid": 730})
        second = compute_request_identity_hash(
            {"appid": 730, "currency": "USD", "endpoint_id": "steam_priceoverview_v1"})
        self.assertEqual(first, second)
        self.assertEqual(len(first), 64)

    def test_request_identity_hash_scalar_boundary(self):
        digest = compute_request_identity_hash(
            {"text": "value", "count": 1, "enabled": True, "optional": None})
        self.assertEqual(len(digest), 64)
        for value in (1.5, [], {}, ("nested",)):
            with self.subTest(value=value), self.assertRaises(ValueError):
                compute_request_identity_hash({"value": value})  # type: ignore[dict-item]

    def test_request_identity_hash_rejects_empty_and_forbidden_fields(self):
        with self.assertRaises(ValueError):
            compute_request_identity_hash({})
        for key in ("cookie", "Authorization", "TOKEN", "sessionid", "Nonce",
                    "timestamp", "url"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                compute_request_identity_hash({key: "whatever"})

    def test_freshness_policy_requires_positive_age(self):
        FreshnessPolicy(max_age=timedelta(minutes=5))
        with self.assertRaises(ValueError):
            FreshnessPolicy(max_age=timedelta(0))

    def test_any_future_timestamp_is_non_actionable(self):
        evaluated_at = datetime(2026, 9, 21, 12, tzinfo=UTC)
        result = assess_freshness(
            evaluated_at + timedelta(microseconds=1),
            FreshnessPolicy(max_age=timedelta(minutes=5)), evaluated_at)
        self.assertIs(result.status, FreshnessStatus.FUTURE_TIMESTAMP)
        self.assertIs(result.actionability, Actionability.NON_ACTIONABLE)

    def test_freshness_fresh_and_stale(self):
        observed_at = datetime(2026, 9, 21, 12, tzinfo=UTC)
        policy = FreshnessPolicy(max_age=timedelta(minutes=5))
        fresh = assess_freshness(observed_at, policy, observed_at + timedelta(minutes=1))
        stale = assess_freshness(observed_at, policy, observed_at + timedelta(minutes=10))
        self.assertIs(fresh.status, FreshnessStatus.FRESH)
        self.assertIs(fresh.actionability, Actionability.ACTIONABLE)
        self.assertIs(stale.status, FreshnessStatus.STALE)
        self.assertIs(stale.actionability, Actionability.NON_ACTIONABLE)

    def test_freshness_has_no_skew_or_override_escape_hatch(self):
        self.assertNotIn("max_future_skew", inspect.signature(FreshnessPolicy).parameters)
        signature = inspect.signature(assess_freshness)
        self.assertNotIn("force", signature.parameters)
        self.assertNotIn("ignore_stale", signature.parameters)

    def test_analysis_run_lifecycle(self):
        make_analysis_run(status=AnalysisRunStatus.RUNNING, finished_at=None)
        finished = datetime(2026, 9, 21, 12, 1, tzinfo=UTC)
        for status in (AnalysisRunStatus.SUCCEEDED, AnalysisRunStatus.FAILED):
            make_analysis_run(status=status, finished_at=finished)
        with self.assertRaises(ValueError):
            make_analysis_run(status=AnalysisRunStatus.RUNNING, finished_at=finished)
        for status in (AnalysisRunStatus.SUCCEEDED, AnalysisRunStatus.FAILED):
            with self.subTest(status=status), self.assertRaises(ValueError):
                make_analysis_run(status=status, finished_at=None)

    def test_analysis_run_rejects_finished_before_started(self):
        started = datetime(2026, 9, 21, 12, tzinfo=UTC)
        with self.assertRaises(ValueError):
            make_analysis_run(started_at=started, status=AnalysisRunStatus.FAILED,
                              finished_at=started - timedelta(seconds=1))

    def test_analysis_run_rejects_invalid_inputs(self):
        with self.assertRaises(ValueError):
            make_analysis_run(
                status=AnalysisRunStatus.SUCCEEDED,
                finished_at=datetime(2026, 9, 21, 12, 1, tzinfo=UTC),
                input_observation_ids=(),
            )
        with self.assertRaises(ValueError):
            make_analysis_run(status="RUNNING")

    def test_running_and_failed_runs_allow_empty_input_observation_ids(self):
        make_analysis_run(
            status=AnalysisRunStatus.RUNNING,
            finished_at=None,
            input_observation_ids=(),
        )
        make_analysis_run(
            status=AnalysisRunStatus.FAILED,
            finished_at=datetime(2026, 9, 21, 12, 1, tzinfo=UTC),
            input_observation_ids=(),
        )


if __name__ == "__main__":
    unittest.main()
