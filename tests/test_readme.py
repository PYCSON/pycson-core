"""The front page must stay true: its links, counts, sample output and SQL are tested."""

from __future__ import annotations

import csv
import io
import json
import re
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from pycson.cli import demo
from pycson.contracts import AuthMode, ItemIdentity, Observation, Provenance, QuoteObservation
from pycson.repository.sqlite_store import SqliteObservationStore

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8")
RESEARCH = ROOT / "research" / "pycson-scan"


def fenced_block(language: str) -> str:
    match = re.search(rf"```{language}\n(.*?)```", README, flags=re.DOTALL)
    assert match is not None, f"README has no {language} block"
    return match.group(1)


def count_tests(directory: Path) -> int:
    pattern = re.compile(r"^\s*def test_", flags=re.MULTILINE)
    return sum(len(pattern.findall(path.read_text(encoding="utf-8"))) for path in directory.glob("test_*.py"))


class ReadmeTests(unittest.TestCase):
    def test_every_relative_link_and_image_points_at_a_file_in_the_repository(self):
        targets = re.findall(r"\]\(([^)#]+)(?:#[^)]*)?\)", README)
        targets += re.findall(r'(?:src|srcset)="([^"]+)"', README)
        local = [t for t in targets if not t.startswith(("http://", "https://"))]
        self.assertGreater(len(local), 15)
        for target in local:
            with self.subTest(target=target):
                self.assertTrue((ROOT / target).exists())

    def test_stated_core_test_count_is_the_real_one(self):
        count = count_tests(ROOT / "tests")
        self.assertIn(f"{count} core tests", README)
        self.assertIn(f"# core: {count} tests", README)

    @unittest.skipUnless(RESEARCH.is_dir(), "research prototype is not present in this checkout")
    def test_stated_research_test_count_is_the_real_one(self):
        count = count_tests(RESEARCH / "tests")
        self.assertIn(f"{count} research tests", README)
        self.assertIn(f"# research: {count} tests", README)

    def test_demo_excerpt_is_real_output(self):
        ticks = iter(range(1, 1000))
        ids = iter(range(1, 1000))
        out = io.StringIO()
        code = demo.main(
            [],
            out=out,
            clock=lambda: datetime(2026, 12, 14, tzinfo=timezone.utc) + timedelta(seconds=next(ticks)),
            id_factory=lambda: f"id-{next(ids)}",
            git_commit="readme-test",
        )
        self.assertEqual(code, demo.EXIT_OK)
        actual = out.getvalue().splitlines()
        excerpt = [line for line in fenced_block("text").splitlines() if line.strip()]
        self.assertGreater(len(excerpt), 6)
        for line in excerpt:
            with self.subTest(line=line):
                self.assertIn(line, actual)

    def test_sql_example_returns_what_the_latest_quotes_view_returns(self):
        start = datetime(2026, 12, 1, tzinfo=timezone.utc)

        def quote(observation_id, item, currency, hours, price):
            return QuoteObservation(
                observation=Observation(
                    observation_id, "steam", start + timedelta(hours=hours),
                    Provenance("steam", "1", "steam.market.priceoverview", "1", "1",
                               AuthMode.ANONYMOUS, "ab" * 32),
                ),
                identity=ItemIdentity(item, item),
                currency=currency,
                lowest_listing_price=Decimal(price),
            )

        with SqliteObservationStore(":memory:") as store:
            for args in (("a1", "Item A", "USD", 0, "1.00"), ("a2", "Item A", "USD", 5, "1.10"),
                         ("a3", "Item A", "USD", 2, "1.05"), ("a4", "Item A", "CNY", 1, "7.00"),
                         ("b1", "Item B", "USD", 3, "9.00"), ("b2", "Item B", "USD", 3, "9.50")):
                store.save_quote_success(quote(*args), ())
            from_readme = store._connection.execute(fenced_block("sql")).fetchall()
            from_view = store._connection.execute(
                "SELECT observation_id, canonical_item_key, currency, observed_at, lowest_listing_price "
                "FROM latest_quotes"
            ).fetchall()
        self.assertEqual(sorted(map(tuple, from_readme)), sorted(map(tuple, from_view)))
        self.assertEqual(sorted(row[0] for row in from_readme), ["a2", "a4", "b2"])

    @unittest.skipUnless(RESEARCH.is_dir(), "research prototype is not present in this checkout")
    def test_headline_numbers_follow_from_the_research_result_files(self):
        with open(RESEARCH / "results" / "benchmarks.csv", encoding="utf-8-sig", newline="") as handle:
            first = list(csv.DictReader(handle))[0]
        self.assertIn(f"{first['before_s']} s → {first['after_s']} s on one core", README)
        summary = json.loads(
            (RESEARCH / "results" / "backtest_351_days" / "summary.json").read_text(encoding="utf-8")
        )
        days = {scenario["days_computed"] for scenario in summary["scenarios"].values()}
        self.assertEqual(days, {351})
        self.assertIn("351-day backtest", README)

    def test_roadmap_does_not_claim_what_is_not_there(self):
        done = re.findall(r"- \[x\] (.+)", README)
        open_items = re.findall(r"- \[ \] (.+)", README)
        self.assertEqual(len(done), 5)
        self.assertIn("Recorded live run of the connector", open_items)
        for module in ("contracts.py", "connectors/steam/priceoverview.py",
                       "repository/sqlite_store.py", "engine/tradeup.py", "cli/demo.py"):
            with self.subTest(module=module):
                self.assertTrue((ROOT / "src" / "pycson" / module).is_file())


if __name__ == "__main__":
    unittest.main()
