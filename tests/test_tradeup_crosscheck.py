"""Cross-check: the core engine against the research prototype's reference model.

``research/pycson-scan/pycson_scan/engine.py`` is an older, separately written
model of the same rules that works in binary floating point. The core engine
works in exact rational arithmetic. On random contracts the two must agree on
every probability, wear band, net value and on the expected value.

Contracts whose exact output float sits within 1e-9 of a wear threshold (or of
the edge of the boundary margin) are left out, because that is exactly where
binary and exact arithmetic are allowed to differ. The test fails if more than
a handful are left out.
"""

from __future__ import annotations

import importlib
import random
import sys
import unittest
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

from pycson.engine.tradeup import (
    DEFAULT_BOUNDARY_MARGIN,
    WEAR_BANDS,
    SkinRange,
    TradeUpInput,
    evaluate_trade_up,
)

RESEARCH_ROOT = Path(__file__).resolve().parents[1] / "research" / "pycson-scan"
REFERENCE_RULES = ("FLOAT_NORMALIZED_V2", "PROB_COLLECTION_SHARE_V2")
WEARS = ("FN", "MW", "FT", "WW", "BS")
TRIALS = 300
TOLERANCE = Fraction(1, 10**9)

D = Decimal


def random_contract(rng: random.Random):
    collections = [f"C{i}" for i in range(rng.randint(1, 3))]

    def float_range():
        return D(rng.randint(0, 30)) / 100, D(rng.randint(50, 100)) / 100

    sources = {}
    pools = {}
    for name in collections:
        low, high = float_range()
        sources[name] = SkinRange(f"{name}-in", name, "mil-spec", low, high)
        pools[name] = tuple(
            SkinRange(f"{name}-out{i}", name, "restricted", *float_range())
            for i in range(rng.randint(1, 4))
        )
    stattrak = rng.random() < 0.3
    inputs = []
    for name in rng.choices(collections, k=10):
        source = sources[name]
        position = D(rng.randint(0, 10_000)) / 10_000
        value = source.min_float + (source.max_float - source.min_float) * position
        inputs.append(TradeUpInput(source, value, D(rng.randint(1, 5_000)) / 100, stattrak))
    used = {item.skin.collection for item in inputs}
    prices = {
        (skin.skin_id, wear): D(rng.randint(1, 500_000)) / 100
        for name in used
        for skin in pools[name]
        for wear in WEARS
    }
    fee = rng.choice((D("0"), D("0.01"), D("0.025"), D("0.15")))
    return inputs, pools, prices, fee


def is_fragile(result) -> bool:
    margin = Fraction(DEFAULT_BOUNDARY_MARGIN)
    for outcome in result.outcomes:
        for _, threshold in WEAR_BANDS[:-1]:
            distance = abs(outcome.output_float - threshold)
            if distance < TOLERANCE or abs(distance - margin) < TOLERANCE:
                return True
    return False


class ReferenceCrossCheckTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (RESEARCH_ROOT / "pycson_scan" / "engine.py").is_file():
            raise unittest.SkipTest("research prototype is not present in this checkout")
        sys.path.insert(0, str(RESEARCH_ROOT))
        try:
            cls.reference = importlib.import_module("pycson_scan.engine")
        finally:
            sys.path.remove(str(RESEARCH_ROOT))

    def reference_result(self, inputs, pools, prices, fee):
        E = self.reference

        def convert(skin: SkinRange, rarity: str):
            return E.Skin(skin.skin_id, rarity, skin.collection,
                          float(skin.min_float), float(skin.max_float))

        ref_inputs = [
            E.Input(convert(item.skin, "Mil"), float(item.float_value), stattrak=item.stattrak)
            for item in inputs
        ]
        ref_pools = {name: [convert(s, "Res") for s in pool] for name, pool in pools.items()}
        ref_prices: dict[str, dict[str, Decimal]] = {}
        for (skin_id, wear), price in prices.items():
            ref_prices.setdefault(skin_id, {})[wear] = price
        total_cost = sum((item.cost for item in inputs), Decimal(0))
        full = E.evaluate(ref_inputs, ref_pools, ref_prices, total_cost, fee,
                          eps=float(DEFAULT_BOUNDARY_MARGIN))
        return full["combos"][REFERENCE_RULES]

    def test_random_contracts_agree_with_the_reference_model(self):
        rng = random.Random(351)
        compared = 0
        for trial in range(TRIALS):
            inputs, pools, prices, fee = random_contract(rng)
            mine = evaluate_trade_up(inputs, pools, prices, fee_rate=fee)
            if is_fragile(mine):
                continue
            reference = self.reference_result(inputs, pools, prices, fee)
            compared += 1
            with self.subTest(trial=trial):
                self.assertTrue(mine.complete)
                self.assertEqual(reference["status"], "COMPLETE")
                rows = sorted(reference["rows"], key=lambda row: row["skin_id"])
                self.assertEqual([r["skin_id"] for r in rows], [o.skin_id for o in mine.outcomes])
                for row, outcome in zip(rows, mine.outcomes):
                    self.assertEqual(row["p"], outcome.probability)
                    self.assertEqual(row["nominal_wear"], outcome.wear)
                    self.assertEqual(row["net_value"], outcome.net_value)
                    self.assertLess(abs(Fraction(row["float"]) - outcome.output_float), TOLERANCE)
                self.assertLess(
                    abs(Fraction(reference["ev_net"]) - mine.expected_profit), Fraction(1, 10**18)
                )
                self.assertEqual(reference["p_profit"], mine.probability_of_profit)
        self.assertGreaterEqual(compared, TRIALS - 10)


if __name__ == "__main__":
    unittest.main()
