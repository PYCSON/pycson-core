"""Tests for the offline one-shot demo (pycson.cli.demo)."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch

from pycson.cli import demo
from pycson.connectors.steam.result_types import CompletedHttpResponse, TransportFailure
from pycson.contracts import AnalysisRunStatus
from pycson.engine.tradeup import SkinRange, evaluate_trade_up
from pycson.repository.sqlite_store import SqliteObservationStore

T0 = datetime(2026, 12, 14, 6, 0, 0, tzinfo=timezone.utc)
REPO_ROOT = Path(__file__).resolve().parents[1]
CATALOGUE = REPO_ROOT / "research" / "pycson-scan" / "data" / "bymykel_skins_376d8bd.json"


class Counter:
    def __init__(self):
        self.value = 0

    def __call__(self) -> str:
        self.value += 1
        return f"id-{self.value:03d}"


class Clock:
    """Advances one second per reading, so every timestamp is distinct and ordered."""

    def __init__(self):
        self.now = T0

    def __call__(self) -> datetime:
        self.now += timedelta(seconds=1)
        return self.now


class EditedTransport(demo.SampleTransport):
    """The sample transport with some replies replaced or removed."""

    def __init__(self, edits):
        self.edits = edits

    def request(self, request, timeout_seconds):
        if request.market_hash_name in self.edits:
            payload = self.edits[request.market_hash_name]
            if payload is None:
                raise TransportFailure("Simulated outage.")
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            return CompletedHttpResponse(200, (("Content-Type", "application/json"),), body)
        return super().request(request, timeout_seconds)


def run(argv=(), **overrides):
    out = io.StringIO()
    options = dict(out=out, clock=Clock(), id_factory=Counter(), git_commit="test-commit")
    options.update(overrides)
    code = demo.main(list(argv), **options)
    return code, out.getvalue()


class HappyPathTests(unittest.TestCase):
    def test_the_whole_pipeline_runs_and_replays(self):
        code, text = run()
        self.assertEqual(code, demo.EXIT_OK)
        for expected in (
            "not market data",
            "OK    AWP | Pink DDPAT (Field-Tested)",
            "FAIL  AK-47 | Redline (Field-Tested)     RESPONSE_NORMALIZATION_FAILURE / PRICE_PARSE_ERROR",
            "quote_observations 3 | normalization_diagnostics 12 | fetch_failures 1",
            "FRESH / ACTIONABLE",
            "cost CNY 33.50 | expected proceeds CNY 35.84 | expected profit CNY 2.34",
            "chance of profit 70.0% | worst case CNY -21.43 | best case CNY 19.03",
            "SUCCEEDED, 3 input observations, engine tradeup-1",
            "replay from the database: identical result",
        ):
            with self.subTest(expected=expected):
                self.assertIn(expected, text)

    def test_output_is_deterministic_and_plain_ascii(self):
        first = run()[1]
        second = run()[1]
        self.assertEqual(first, second)
        self.assertTrue(first.isascii())

    def test_printed_figures_match_an_independent_hand_calculation(self):
        # average normalised float: (7 * 0.10/0.5 + 3 * 0.18/0.6) / 10 = 0.23
        nets = {"awp": Decimal("46.50") * Decimal("0.85"), "usp": Decimal("61.80") * Decimal("0.85"),
                "p2000": Decimal("14.20") * Decimal("0.85")}
        proceeds = (Fraction(7, 20) * Fraction(nets["awp"]) + Fraction(7, 20) * Fraction(nets["usp"])
                    + Fraction(3, 10) * Fraction(nets["p2000"]))
        self.assertEqual(proceeds, Fraction(3584025, 100000))
        result = evaluate_trade_up(
            demo.example_inputs(), demo.OUTPUT_POOLS,
            {("AWP | Pink DDPAT", "FT"): Decimal("46.50"), ("USP-S | Road Rash", "FT"): Decimal("61.80"),
             ("P2000 | Amber Fade", "MW"): Decimal("14.20")},
            fee_rate=Decimal("0.15"),
        )
        self.assertEqual(result.expected_net_proceeds, proceeds)
        self.assertEqual(result.expected_profit, proceeds - Fraction("33.50"))
        floats = {o.skin_id: o.output_float for o in result.outcomes}
        self.assertEqual(floats["AWP | Pink DDPAT"], Fraction(2302, 10000))
        self.assertEqual(floats["P2000 | Amber Fade"], Fraction(92, 1000))

    def test_the_contract_decides_which_quotes_are_fetched(self):
        names = [q.market_hash_name for q in demo.needed_quotes(demo.example_inputs())]
        self.assertEqual(names, [
            "AWP | Pink DDPAT (Field-Tested)",
            "P2000 | Amber Fade (Minimal Wear)",
            "USP-S | Road Rash (Field-Tested)",
        ])
        self.assertTrue(set(names) < set(demo.SAMPLE_RESPONSES))

    def test_no_network_connection_is_opened(self):
        with patch("http.client.HTTPSConnection", side_effect=AssertionError("network used")), \
             patch("socket.create_connection", side_effect=AssertionError("network used")):
            code, _ = run()
        self.assertEqual(code, demo.EXIT_OK)


class FailClosedTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db = Path(directory.name) / "evidence.sqlite3"

    def stored_runs(self):
        with SqliteObservationStore(self.db) as store:
            ids = [row[0] for row in store._connection.execute(
                "SELECT run_id FROM analysis_runs ORDER BY run_seq")]
            return [store.get_analysis_run(run_id) for run_id in ids], store.counts()

    def test_stale_quotes_stop_the_run_and_the_failed_run_is_recorded(self):
        code, text = run(["--db", str(self.db), "--age-hours", "24"])
        self.assertEqual(code, demo.EXIT_NOT_ACTIONABLE)
        self.assertIn("STALE / NON_ACTIONABLE", text)
        self.assertIn("fails closed", text)
        self.assertNotIn("expected profit", text)
        runs, counts = self.stored_runs()
        self.assertEqual([r.status for r in runs], [AnalysisRunStatus.FAILED])
        self.assertEqual(counts["quote_observations"], 3)

    def test_a_longer_freshness_limit_must_be_asked_for_explicitly(self):
        code, _ = run(["--age-hours", "1"])
        self.assertEqual(code, demo.EXIT_NOT_ACTIONABLE)
        code, text = run(["--age-hours", "1", "--max-age-minutes", "120"])
        self.assertEqual(code, demo.EXIT_OK)
        self.assertIn("age 1:00:0", text)

    def test_a_missing_price_is_not_replaced_by_the_median_or_by_zero(self):
        edits = {"USP-S | Road Rash (Field-Tested)": {"success": True, "median_price": "¥ 60.90"}}
        code, text = run(["--db", str(self.db)], transport=EditedTransport(edits))
        self.assertEqual(code, demo.EXIT_NOT_ACTIONABLE)
        self.assertIn("a price is missing", text)
        self.assertNotIn("expected profit", text)
        runs, _ = self.stored_runs()
        self.assertEqual(runs[0].status, AnalysisRunStatus.FAILED)
        self.assertEqual(len(runs[0].input_observation_ids), 3)

    def test_an_outage_for_a_needed_item_stops_the_run(self):
        edits = {"P2000 | Amber Fade (Minimal Wear)": None}
        code, text = run(["--db", str(self.db)], transport=EditedTransport(edits))
        self.assertEqual(code, demo.EXIT_NOT_ACTIONABLE)
        self.assertIn("TRANSPORT_HTTP_FAILURE / TRANSPORT_ERROR", text)
        self.assertIn("no stored quote", text)
        runs, counts = self.stored_runs()
        self.assertEqual(counts["fetch_failures"], 2)
        self.assertEqual(len(runs[0].input_observation_ids), 2)


class DatabaseOptionTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)

    def test_db_option_keeps_the_evidence_and_later_runs_append(self):
        db = self.directory / "evidence.sqlite3"
        ids = Counter()
        clock = Clock()
        self.assertEqual(run(["--db", str(db)], id_factory=ids, clock=clock)[0], demo.EXIT_OK)
        self.assertEqual(run(["--db", str(db)], id_factory=ids, clock=clock)[0], demo.EXIT_OK)
        with SqliteObservationStore(db) as store:
            self.assertEqual(
                store.counts(),
                {"quote_observations": 6, "normalization_diagnostics": 24, "fetch_failures": 2,
                 "analysis_runs": 2, "analysis_run_inputs": 6, "analysis_run_outputs": 0},
            )
            history = store.quote_history(
                source="steam", canonical_item_key="AWP | Pink DDPAT (Field-Tested)", currency="CNY")
            self.assertEqual(len(history), 2)
            latest = store.latest_quote(
                source="steam", canonical_item_key="AWP | Pink DDPAT (Field-Tested)", currency="CNY")
            self.assertEqual(latest, history[-1])

    def test_the_recorded_run_names_the_versions_and_commit_it_ran_with(self):
        db = self.directory / "evidence.sqlite3"
        run(["--db", str(db)])
        with SqliteObservationStore(db) as store:
            run_id = store._connection.execute("SELECT run_id FROM analysis_runs").fetchone()[0]
            stored = store.get_analysis_run(run_id)
        self.assertEqual(stored.git_commit, "test-commit")
        self.assertEqual(stored.engine_version, "tradeup-1")
        self.assertEqual(stored.connector_versions, {"steam": "1"})
        self.assertEqual(stored.config_hash, demo.config_hash(Decimal("0.15"), timedelta(minutes=15)))

    def test_a_database_inside_the_source_tree_is_refused(self):
        target = REPO_ROOT / "tests" / "should-not-exist.sqlite3"
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            code, text = run(["--db", str(target)])
        self.assertEqual(code, demo.EXIT_USAGE)
        self.assertEqual(text, "")
        self.assertIn("outside the source tree", stderr.getvalue())
        self.assertFalse(target.exists())

    def test_a_missing_directory_is_refused(self):
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            code, _ = run(["--db", str(self.directory / "nope" / "evidence.sqlite3")])
        self.assertEqual(code, demo.EXIT_USAGE)
        self.assertFalse((self.directory / "nope").exists())


class ArgumentTests(unittest.TestCase):
    def test_bad_arguments_exit_with_the_usage_code(self):
        for argv in (["--fee-rate", "1"], ["--fee-rate", "abc"], ["--fee-rate", "-0.1"],
                     ["--max-age-minutes", "0"], ["--age-hours", "-1"], ["--unknown"]):
            with self.subTest(argv=argv):
                with contextlib.redirect_stderr(io.StringIO()):
                    try:
                        code = run(argv)[0]
                    except SystemExit as exit_:
                        code = exit_.code
                self.assertEqual(code, demo.EXIT_USAGE)

    def test_config_hash_changes_with_the_configuration(self):
        base = demo.config_hash(Decimal("0.15"), timedelta(minutes=15))
        self.assertEqual(base, demo.config_hash(Decimal("0.15"), timedelta(minutes=15)))
        self.assertNotEqual(base, demo.config_hash(Decimal("0.10"), timedelta(minutes=15)))
        self.assertNotEqual(base, demo.config_hash(Decimal("0.15"), timedelta(minutes=30)))
        self.assertRegex(base, r"^[0-9a-f]{64}$")


@unittest.skipUnless(CATALOGUE.is_file(), "research catalogue is not present in this checkout")
class CatalogueFactTests(unittest.TestCase):
    """The demo's hard-coded skins must match the third-party catalogue."""

    RARITY_NAMES = {"Mil-Spec Grade": "mil-spec", "Restricted": "restricted"}

    @classmethod
    def setUpClass(cls):
        cls.skins = json.loads(CATALOGUE.read_text(encoding="utf-8"))

    def catalogue_entry(self, name):
        matches = [s for s in self.skins if s["name"] == name]
        self.assertEqual(len(matches), 1, name)
        return matches[0]

    def assert_matches_catalogue(self, skin: SkinRange):
        entry = self.catalogue_entry(skin.skin_id)
        self.assertEqual(Decimal(str(entry["min_float"])), skin.min_float)
        self.assertEqual(Decimal(str(entry["max_float"])), skin.max_float)
        self.assertEqual(self.RARITY_NAMES[entry["rarity"]["name"]], skin.rarity)
        self.assertEqual([c["name"] for c in entry["collections"]], [skin.collection])

    def test_input_and_output_skins_match(self):
        skins = [s for s, *_ in demo.EXAMPLE_INPUTS] + [s for pool in demo.OUTPUT_POOLS.values() for s in pool]
        for skin in skins:
            with self.subTest(skin=skin.skin_id):
                self.assert_matches_catalogue(skin)

    def test_output_pools_are_complete(self):
        for collection, pool in demo.OUTPUT_POOLS.items():
            with self.subTest(collection=collection):
                expected = sorted(
                    s["name"] for s in self.skins
                    if s["rarity"]["name"] == "Restricted"
                    and [c["name"] for c in s.get("collections") or []] == [collection]
                )
                self.assertEqual(sorted(s.skin_id for s in pool), expected)


if __name__ == "__main__":
    unittest.main()
