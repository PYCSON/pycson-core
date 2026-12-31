import unittest
from fractions import Fraction as F
from itertools import product
from card_bound import PRODUCTS, audit, bound, cash_example, cost, gross, scenarios


def fixture():
    cards = [[pid, 25000, 12] for pid in PRODUCTS]
    return dict(cards=[cards, [row[:] for row in cards]], cny_per_usd='7',
                material_ms=[[[s, s+1]]*2 for s in (0, 8, 16)],
                book_ms=[[[s, s+1]]*4 for s in (4, 12)],
                materials=[[[1700+i, 300] for i in range(4)],
                           [[4000+i, 400] for i in range(7)]],
                distinct_listing_counts=[11]*3, exact_matches=[[1]*11]*2,
                pins=[0, 1, 4, 5, 6, 7, 8, 9])


class CardBound(unittest.TestCase):
    def test_aggregate_not_depth(self):
        d = fixture()
        x = audit(d)
        for read in d['cards']:
            read[0][2] = 1
        y = audit(d)
        self.assertEqual(x['fixed8_plus2'], y['fixed8_plus2'])
        self.assertEqual(x['verified_buyers'], [0]*4)
        self.assertIsNone(x['net_ev_usd'])
        self.assertFalse(x['locked'])

    def test_changed_or_wrong_product(self):
        for k in range(3):
            d = fixture()
            d['cards'][1][0][k] += 1
            with self.assertRaises(ValueError):
                audit(d)
        for r in d['cards']:
            r.reverse()
        d['cards'][0] = d['cards'][1]
        with self.assertRaises(ValueError):
            audit(d)

    def test_tied_milliseconds(self):
        d = fixture()
        d['book_ms'][0][0][0] = 1
        x = audit(d)
        self.assertFalse(x['timing']['strict_ms'])
        self.assertEqual(x['eligible_windows_added'], 0)
        d['book_ms'][0][0][0] = 0
        with self.assertRaises(ValueError):
            audit(d)

    def test_missing_or_replaced(self):
        for k in ('exact_matches', 'material_ms', 'pins'):
            d = fixture()
            if k == 'exact_matches':
                d[k][0][0] = 0
            elif k == 'pins':
                d[k][0] = 2
            else:
                d[k][-1][-1][1] = 30001
            with self.assertRaises(ValueError):
                audit(d)

    def test_family_relaxation(self):
        pool = [(0, 300)]*4+[(1, 400)]*7
        pins = set(fixture()['pins'])
        self.assertEqual(scenarios(pool, pins, 9), {6:3300, 7:3300, 8:3400})
        self.assertEqual(scenarios(pool, pins, 10), {6:3600, 7:3700})
        self.assertEqual(gross([100, 300, 100, 100], 8), F(9, 5))

    def test_against_exhaustive_binary_subsets(self):
        pool = [(i%2, 70+i*i) for i in range(12)]
        for n in (9, 10):
            all_spends = {}
            for bits in product([0, 1], repeat=12):
                if sum(bits) != n or not all(bits[:8]):
                    continue
                total = sum(p*b for b, (_, p) in zip(bits, pool))
                g = sum(bits[1::2])
                for k in ({g} if n == 10 else {g, g+1}):
                    all_spends.setdefault(k, []).append(total)
            self.assertEqual(scenarios(pool, set(range(8)), n),
                             {k:min(v) for k, v in all_spends.items()})

    def test_one_cent_and_fee_can_reverse_stage(self):
        fx = F(200)/(cost(3000)-1)
        self.assertFalse(bound({6:3000}, [20000]*4, fx)['stage_excluded'])
        self.assertTrue(bound({6:3001}, [20000]*4, fx)['stage_excluded'])
        d = fixture()
        d['cny_per_usd'] = str(F(250)/(cost(3300)-1))
        x = audit(d)
        self.assertFalse(x['fixed8_plus1_plus_free']['stage_excluded'])
        self.assertTrue(x['fixed8_plus1_plus_free_sale_fee']['stage_excluded'])

    def test_fee_assumptions(self):
        self.assertEqual(cash_example(10000, 1), 9740)
        self.assertEqual(cash_example(40000, 1), 39441)
        self.assertEqual(cash_example(40000, 100), 39360)
        self.assertIsNone(cash_example(2000000, 1))


if __name__ == '__main__':
    unittest.main()
