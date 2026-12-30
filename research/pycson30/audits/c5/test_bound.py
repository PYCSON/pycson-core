import json
from fractions import Fraction as F
from pathlib import Path
import sys
import unittest

import bound as b

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "same_window"))
import verify as v
import ten


def best_alternative(fen):
    # Floor the sale fee to fen, charge only proportional withdrawal.
    # This is an upper envelope even if the posted minimum also applies.
    left = F(fen - fen // 100, 100) * F(".99")
    return (left * F(".99") / v.FX - 1) * F(".99")


class FeeBoundary(unittest.TestCase):
    def test_original_payout_downstep(self):
        self.assertGreater(v.payouts(10153), v.payouts(10154))
        for p in (100, 10153, 10154, 10155, 20304, 2000000):
            for q in (p - 1, p, p + 1, 20001):
                for cost in (40, 100):
                    self.assertLessEqual(best_alternative(q) - cost,
                                         b.cap(cost, v.payouts(p) - cost, F(q-p, 100)))

    def test_full_rounding_cycle(self):
        # 2,000,000 fen advances the original net-of-sale by exactly
        # 197 withdrawal increments of 10,000 fen. Integer residuals in
        # ten-millionths of one yuan. p and q vary independently.
        worst_old = best_extra = 0
        for p in range(1, 2_000_001):
            after_sale = p - (15*p + 999)//1000
            old = after_sale - 100 * ((after_sale + 9999)//10000)
            worst_old = max(worst_old, 97515*p - 100000*old)
            best_extra = max(best_extra, 99000*(p-p//100) - 98010*p)
        self.assertGreater(worst_old, 10_000_000)
        self.assertLessEqual(worst_old, b.LOSS*10_000_000)
        self.assertLessEqual(best_extra, b.BONUS*10_000_000)

    def test_current_four_output_weights_and_stress(self):
        # First element is the next quote after removing the strongest.
        books = [[24000, 19999, p, 9800] for p in (10153, 10154, 15501, 18900)]
        # Deliberately vary direction and magnitude by output.
        delta = [-750, 721, -90, 39]
        for g in range(1, 10):
            weights = [F(g, 20)] * 2 + [F(10-g, 20)] * 2
            premium = sum(w*d for w, d in zip(weights, delta)) / 100
            for mills in (32001, 78000, 170500):
                report, regular, stress = ten.after_removal(books, g, mills)
                self.assertFalse(report['receipt_verified'])
                normal = (F(mills, 1000)*F("1.039") + F(".35")) * v.CARRY
                for multiplier, ev in [(1, regular), (F("1.01"), stress)]:
                    cost = normal * multiplier
                    base = sum(w*v.payouts(book[2]) for w, book in zip(weights, books))
                    self.assertEqual(ev, base - cost)
                    new = sum(w*best_alternative(book[2]+d)
                              for w, book, d in zip(weights, books, delta))
                    self.assertLessEqual(new - cost, b.cap(cost, ev, premium))

    def test_limit_and_inverse(self):
        self.assertLess(b.cap(F("167.47"), -1), 0)
        self.assertEqual(b.cap(b.COST_LIMIT, -1), 0)
        self.assertGreater(b.cap(F("167.48"), -1), 0)
        for target in (-1, 0, 1):
            change = b.required_premium(40, -1, target)
            self.assertEqual(b.cap(40, -1, change), target)
        self.assertGreater(b.required_premium(40, -1, 0), F("4.5127"))
        self.assertLess(b.cap(40, -1, F("4.51")), 0)
        self.assertGreater(b.cap(40, -1, F("4.52")), 0)

    def test_reject_rounded_or_missing_values(self):
        for value in (None, False, -1.0, "0"):
            with self.assertRaises(TypeError):
                b.cap(40, value)
        with self.assertRaises(ValueError):
            b.cap(0, -1)

    def test_saved_report_and_outward_rounding(self):
        self.assertEqual(json.loads((HERE/'bound.json').read_text()), b.report())
        for row in b.report()['scenarios']:
            cost = F(row['all_in_usd'])
            self.assertGreaterEqual(F(row['rank3_no_premium_cap_usd']), b.cap(cost, -1))
            self.assertLessEqual(F(row['required_rank3_premium_cny']),
                                 b.required_premium(cost, -1, 0))


if __name__ == "__main__":
    unittest.main()
