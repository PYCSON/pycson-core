"""Characterization tests for the trade-up engine (pycson.engine.tradeup).

The checklist follows ADR-0001, "Trade-up engine characterization": classic
mode, probability mass, deterministic replay, fee boundaries, float and wear
boundaries, StatTrak mismatch, missing output pool, invalid and missing prices.
The five-covert contract is not implemented and is rejected explicitly.
"""

from __future__ import annotations

import random
import unittest
from decimal import Decimal, getcontext, localcontext
from fractions import Fraction

from pycson.engine.tradeup import (
    ENGINE_VERSION,
    RARITIES,
    SkinRange,
    TradeUpError,
    TradeUpInput,
    evaluate_trade_up,
    to_decimal,
    wear_band,
)

D = Decimal


def skin(skin_id, collection, rarity="mil-spec", low="0", high="1"):
    return SkinRange(skin_id, collection, rarity, D(low), D(high))


A1 = skin("a1", "A")
B1 = skin("b1", "B", low="0.06", high="0.80")
X1 = skin("x1", "A", "restricted", "0.00", "0.50")
X2 = skin("x2", "A", "restricted", "0.10", "0.90")
Y1 = skin("y1", "B", "restricted")
POOLS = {"A": (X1, X2), "B": (Y1,)}
PRICES = {("x1", "MW"): D("10.00"), ("x2", "FT"): D("4.00"), ("y1", "FT"): D("30.00")}


def classic_inputs(cost="1.20"):
    """Seven inputs from A at 0.10 and three from B at 0.43: average 0.22 exactly."""
    return [TradeUpInput(A1, D("0.10"), D(cost))] * 7 + [TradeUpInput(B1, D("0.43"), D(cost))] * 3


def uniform_inputs(float_value, *, low="0", high="1"):
    source = skin("s", "S", low=low, high=high)
    return [TradeUpInput(source, D(float_value), D("1"))] * 10


class ClassicModeTests(unittest.TestCase):
    def test_hand_computed_contract(self):
        result = evaluate_trade_up(classic_inputs(), POOLS, PRICES)
        by_id = {outcome.skin_id: outcome for outcome in result.outcomes}

        self.assertEqual(by_id["x1"].probability, Fraction(7, 20))
        self.assertEqual(by_id["x2"].probability, Fraction(7, 20))
        self.assertEqual(by_id["y1"].probability, Fraction(3, 10))

        self.assertEqual(by_id["x1"].output_float, Fraction(11, 100))
        self.assertEqual(by_id["x2"].output_float, Fraction(276, 1000))
        self.assertEqual(by_id["y1"].output_float, Fraction(22, 100))
        self.assertEqual([by_id[k].wear for k in ("x1", "x2", "y1")], ["MW", "FT", "FT"])

        self.assertTrue(result.complete)
        self.assertEqual(result.total_cost, D("12.00"))
        self.assertEqual(result.expected_net_proceeds, Fraction(139, 10))
        self.assertEqual(result.expected_profit, Fraction(19, 10))
        self.assertEqual(result.probability_of_profit, Fraction(3, 10))
        self.assertEqual(result.worst_case_profit, D("-8.00"))
        self.assertEqual(result.best_case_profit, D("18.00"))

    def test_seller_fee_is_taken_from_every_outcome(self):
        result = evaluate_trade_up(classic_inputs(), POOLS, PRICES, fee_rate=D("0.025"))
        nets = {outcome.skin_id: outcome.net_value for outcome in result.outcomes}
        self.assertEqual(nets, {"x1": D("9.75000"), "x2": D("3.90000"), "y1": D("29.25000")})
        self.assertEqual(result.expected_net_proceeds, Fraction(135525, 10000))
        self.assertEqual(to_decimal(result.expected_profit), D("1.5525"))
        self.assertEqual({o.skin_id: o.sale_price for o in result.outcomes}["y1"], D("30.00"))

    def test_outcomes_are_sorted_by_skin_id(self):
        result = evaluate_trade_up(classic_inputs(), POOLS, PRICES)
        self.assertEqual([o.skin_id for o in result.outcomes], ["x1", "x2", "y1"])

    def test_engine_version_is_declared(self):
        self.assertEqual(ENGINE_VERSION, "tradeup-1")


class ProbabilityMassTests(unittest.TestCase):
    def test_probabilities_sum_to_exactly_one_for_random_pools(self):
        rng = random.Random(20261214)
        for trial in range(200):
            collections = [f"C{i}" for i in range(rng.randint(1, 5))]
            pools = {
                c: tuple(skin(f"{c}-out{i}", c, "restricted") for i in range(rng.randint(1, 7)))
                for c in collections
            }
            inputs = [
                TradeUpInput(skin(f"in-{c}", c), D("0.5"), D("1"))
                for c in rng.choices(collections, k=10)
            ]
            result = evaluate_trade_up(inputs, pools, {})
            with self.subTest(trial=trial):
                self.assertEqual(sum(o.probability for o in result.outcomes), 1)
                self.assertTrue(all(o.probability > 0 for o in result.outcomes))

    def test_unused_collections_get_no_probability(self):
        pools = dict(POOLS, Z=(skin("z1", "Z", "restricted"),))
        result = evaluate_trade_up(classic_inputs(), pools, PRICES)
        self.assertNotIn("z1", [o.skin_id for o in result.outcomes])


class DeterministicReplayTests(unittest.TestCase):
    def test_same_inputs_give_the_same_result(self):
        first = evaluate_trade_up(classic_inputs(), POOLS, PRICES, fee_rate=D("0.15"))
        second = evaluate_trade_up(classic_inputs(), POOLS, PRICES, fee_rate=D("0.15"))
        self.assertEqual(first, second)

    def test_input_order_does_not_matter(self):
        inputs = classic_inputs()
        shuffled = inputs[:]
        random.Random(7).shuffle(shuffled)
        self.assertEqual(
            evaluate_trade_up(inputs, POOLS, PRICES), evaluate_trade_up(shuffled, POOLS, PRICES)
        )

    def test_result_does_not_depend_on_the_callers_decimal_context(self):
        expected = evaluate_trade_up(classic_inputs(), POOLS, PRICES, fee_rate=D("0.025"))
        with localcontext() as context:
            context.prec = 2
            self.assertEqual(
                evaluate_trade_up(classic_inputs(), POOLS, PRICES, fee_rate=D("0.025")), expected
            )
        self.assertEqual(getcontext().prec, 28)

    def test_money_that_cannot_be_represented_exactly_is_an_error_not_a_rounding(self):
        prices = dict(PRICES)
        prices[("y1", "FT")] = D("1." + "1" * 90)
        with self.assertRaises(TradeUpError) as caught:
            evaluate_trade_up(classic_inputs(), POOLS, prices, fee_rate=D("0.025"))
        self.assertEqual(caught.exception.code, "PRECISION_EXCEEDED")


class FeeBoundaryTests(unittest.TestCase):
    def test_accepted_and_rejected_fee_rates(self):
        for fee in ("0", "0.01", "0.999"):
            with self.subTest(fee=fee):
                self.assertTrue(evaluate_trade_up(classic_inputs(), POOLS, PRICES, fee_rate=D(fee)).complete)
        for fee in (D("1"), D("1.5"), D("-0.01"), D("NaN"), D("Infinity"), 0.025, "0.025", None):
            with self.subTest(fee=fee):
                with self.assertRaises(TradeUpError) as caught:
                    evaluate_trade_up(classic_inputs(), POOLS, PRICES, fee_rate=fee)
                self.assertEqual(caught.exception.code, "FEE_RATE_INVALID")


class FloatAndWearBoundaryTests(unittest.TestCase):
    def test_wear_band_thresholds_are_exclusive_upper_bounds(self):
        cases = {
            "0": "FN", "0.0699999": "FN", "0.07": "MW", "0.1499999": "MW", "0.15": "FT",
            "0.3799999": "FT", "0.38": "WW", "0.4499999": "WW", "0.45": "BS", "1": "BS",
        }
        for value, expected in cases.items():
            with self.subTest(value=value):
                self.assertEqual(wear_band(Fraction(D(value))), expected)

    def test_normalisation_uses_each_input_skins_own_range(self):
        # 0.43 in a 0.06-0.80 range is exactly half way.
        result = evaluate_trade_up(uniform_inputs("0.43", low="0.06", high="0.80"),
                                   {"S": (skin("out", "S", "restricted", "0.10", "0.30"),)}, {})
        self.assertEqual(result.outcomes[0].output_float, Fraction(20, 100))

    def test_output_float_spans_the_output_range(self):
        pool = {"S": (skin("out", "S", "restricted", "0.21", "0.79"),)}
        lowest = evaluate_trade_up(uniform_inputs("0"), pool, {}).outcomes[0].output_float
        highest = evaluate_trade_up(uniform_inputs("1"), pool, {}).outcomes[0].output_float
        self.assertEqual((lowest, highest), (Fraction(21, 100), Fraction(79, 100)))

    def test_exactly_on_a_threshold_is_valued_at_the_cheaper_side(self):
        pool = {"S": (skin("out", "S", "restricted"),)}
        prices = {("out", "FN"): D("100"), ("out", "MW"): D("40")}
        outcome = evaluate_trade_up(uniform_inputs("0.07"), pool, prices).outcomes[0]
        self.assertEqual((outcome.wear, outcome.near_boundary, outcome.net_value), ("MW", True, D("40")))

        just_below = evaluate_trade_up(uniform_inputs("0.069999"), pool, prices).outcomes[0]
        self.assertEqual((just_below.wear, just_below.near_boundary, just_below.net_value),
                         ("FN", True, D("40")))

        clear = evaluate_trade_up(uniform_inputs("0.0699"), pool, prices).outcomes[0]
        self.assertEqual((clear.wear, clear.near_boundary, clear.net_value), ("FN", False, D("100")))

    def test_margin_zero_switches_the_conservative_valuation_off(self):
        pool = {"S": (skin("out", "S", "restricted"),)}
        prices = {("out", "FN"): D("100"), ("out", "MW"): D("40")}
        outcome = evaluate_trade_up(uniform_inputs("0.069999"), pool, prices,
                                    boundary_margin=D("0")).outcomes[0]
        self.assertEqual((outcome.near_boundary, outcome.net_value), (False, D("100")))

    def test_a_band_the_output_skin_cannot_reach_is_never_used(self):
        # The output cannot be Factory New, so sitting on 0.07 is not a risk.
        pool = {"S": (skin("out", "S", "restricted", "0.07", "0.50"),)}
        outcome = evaluate_trade_up(uniform_inputs("0"), pool, {("out", "MW"): D("5")}).outcomes[0]
        self.assertEqual((outcome.wear, outcome.near_boundary, outcome.net_value), ("MW", False, D("5")))

    def test_near_boundary_needs_both_prices_to_be_complete(self):
        pool = {"S": (skin("out", "S", "restricted"),)}
        result = evaluate_trade_up(uniform_inputs("0.07"), pool, {("out", "MW"): D("40")})
        self.assertFalse(result.complete)

    def test_invalid_floats_and_ranges(self):
        pool = {"S": (skin("out", "S", "restricted"),)}
        cases = {
            "INPUT_FLOAT_OUT_OF_RANGE": [TradeUpInput(skin("s", "S", low="0.1", high="0.5"), D("0.6"), D("1"))] * 10,
            "INPUT_FLOAT_INVALID": [TradeUpInput(skin("s", "S"), 0.25, D("1"))] * 10,
            "FLOAT_RANGE_INVALID": [TradeUpInput(skin("s", "S", low="0.5", high="0.5"), D("0.5"), D("1"))] * 10,
        }
        for code, inputs in cases.items():
            with self.subTest(code=code):
                with self.assertRaises(TradeUpError) as caught:
                    evaluate_trade_up(inputs, pool, {})
                self.assertEqual(caught.exception.code, code)
        with self.assertRaises(TradeUpError) as caught:
            evaluate_trade_up(uniform_inputs("0.5"), {"S": (skin("out", "S", "restricted", "0.9", "0.2"),)}, {})
        self.assertEqual(caught.exception.code, "FLOAT_RANGE_INVALID")
        with self.assertRaises(TradeUpError) as caught:
            evaluate_trade_up(uniform_inputs("0.5"), pool, {}, boundary_margin=D("0.05"))
        self.assertEqual(caught.exception.code, "BOUNDARY_MARGIN_INVALID")


class ContractShapeTests(unittest.TestCase):
    def assert_code(self, code, inputs, pools=POOLS, prices=PRICES):
        with self.assertRaises(TradeUpError) as caught:
            evaluate_trade_up(inputs, pools, prices)
        self.assertEqual(caught.exception.code, code)

    def test_exactly_ten_inputs(self):
        self.assert_code("INPUT_COUNT", classic_inputs()[:9])
        self.assert_code("INPUT_COUNT", classic_inputs() + classic_inputs()[:1])
        self.assert_code("INPUT_COUNT", [])

    def test_stattrak_mismatch(self):
        inputs = classic_inputs()
        inputs[0] = TradeUpInput(A1, D("0.10"), D("1.20"), stattrak=True)
        self.assert_code("STATTRAK_MIXED", inputs)
        all_stattrak = [TradeUpInput(i.skin, i.float_value, i.cost, stattrak=True) for i in classic_inputs()]
        self.assertTrue(evaluate_trade_up(all_stattrak, POOLS, PRICES).complete)

    def test_rarity_rules(self):
        mixed = classic_inputs()
        mixed[0] = TradeUpInput(skin("a2", "A", "industrial"), D("0.10"), D("1"))
        self.assert_code("RARITY_MISMATCH", mixed)
        unknown = [TradeUpInput(skin("a3", "A", "contraband"), D("0.1"), D("1"))] * 10
        self.assert_code("RARITY_UNKNOWN", unknown)

    def test_the_top_rarity_cannot_be_traded_up(self):
        # The five-covert contract is a different contract and is not implemented.
        covert = [TradeUpInput(skin("c", "A", RARITIES[-1]), D("0.1"), D("1"))] * 10
        self.assert_code("NO_NEXT_RARITY", covert)

    def test_missing_output_pool(self):
        self.assert_code("NO_OUTPUT_POOL", classic_inputs(), pools={"A": (X1, X2)})
        self.assert_code("NO_OUTPUT_POOL", classic_inputs(), pools={"A": (X1, X2), "B": ()})

    def test_pool_members_must_match_collection_and_be_one_rarity_up(self):
        self.assert_code("POOL_COLLECTION_MISMATCH", classic_inputs(), pools={"A": (X1, Y1), "B": (Y1,)})
        same_rarity = skin("x9", "A", "mil-spec")
        self.assert_code("POOL_RARITY_MISMATCH", classic_inputs(), pools={"A": (same_rarity,), "B": (Y1,)})
        two_up = skin("x8", "A", "classified")
        self.assert_code("POOL_RARITY_MISMATCH", classic_inputs(), pools={"A": (two_up,), "B": (Y1,)})

    def test_duplicate_output_ids(self):
        self.assert_code("DUPLICATE_OUTPUT", classic_inputs(), pools={"A": (X1, X1), "B": (Y1,)})

    def test_invalid_costs(self):
        for cost in (D("-1"), D("NaN"), 1.2, None):
            with self.subTest(cost=cost):
                inputs = classic_inputs()
                inputs[3] = TradeUpInput(A1, D("0.10"), cost)
                self.assert_code("COST_INVALID", inputs)


class PriceTests(unittest.TestCase):
    def test_a_missing_price_makes_the_result_incomplete_never_zero(self):
        prices = dict(PRICES)
        del prices[("x2", "FT")]
        result = evaluate_trade_up(classic_inputs(), POOLS, prices)
        self.assertFalse(result.complete)
        for field in ("expected_net_proceeds", "expected_profit", "probability_of_profit",
                      "worst_case_profit", "best_case_profit"):
            with self.subTest(field=field):
                self.assertIsNone(getattr(result, field))
        by_id = {o.skin_id: o for o in result.outcomes}
        self.assertIsNone(by_id["x2"].net_value)
        self.assertIsNone(by_id["x2"].sale_price)
        self.assertEqual(by_id["y1"].net_value, D("30.00"))
        self.assertEqual(result.total_cost, D("12.00"))

    def test_a_price_for_another_wear_does_not_count(self):
        prices = dict(PRICES)
        del prices[("x2", "FT")]
        prices[("x2", "MW")] = D("99")
        self.assertFalse(evaluate_trade_up(classic_inputs(), POOLS, prices).complete)

    def test_a_zero_price_is_a_fact_and_is_used(self):
        prices = dict(PRICES)
        prices[("x2", "FT")] = D("0")
        result = evaluate_trade_up(classic_inputs(), POOLS, prices)
        self.assertTrue(result.complete)
        self.assertEqual(result.expected_net_proceeds, Fraction(125, 10))

    def test_invalid_prices_are_rejected(self):
        for bad in (D("-0.01"), D("NaN"), D("Infinity"), 4.0, "4.00", None):
            with self.subTest(bad=bad):
                prices = dict(PRICES)
                prices[("x2", "FT")] = bad
                with self.assertRaises(TradeUpError) as caught:
                    evaluate_trade_up(classic_inputs(), POOLS, prices)
                self.assertEqual(caught.exception.code, "PRICE_INVALID")


class DisplayRoundingTests(unittest.TestCase):
    def test_half_even_rounding_of_exact_results(self):
        cases = [
            (Fraction(1, 3), 4, "0.3333"), (Fraction(2, 3), 4, "0.6667"),
            (Fraction(5, 100000), 4, "0.0000"), (Fraction(15, 100000), 4, "0.0002"),
            (Fraction(-15, 100000), 4, "-0.0002"), (Fraction(125, 1000), 2, "0.12"),
            (Fraction(135, 1000), 2, "0.14"), (Fraction(19, 10), 2, "1.90"), (Fraction(7), 0, "7"),
        ]
        for value, places, expected in cases:
            with self.subTest(value=value, places=places):
                self.assertEqual(str(to_decimal(value, places)), expected)


if __name__ == "__main__":
    unittest.main()
