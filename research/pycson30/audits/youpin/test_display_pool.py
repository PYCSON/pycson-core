import unittest
from copy import deepcopy
from fractions import Fraction as F
from itertools import combinations
from math import comb

from display_pool import audit, cost, limits


def sample():
    book = [[1, p] for p in (9500, 9000, 9000, 9000, 8500, 7800, 7300, 7000)]
    books = [deepcopy(book) for _ in range(4)]
    return dict(material_ms=[[[0,1]]*2, [[4,5]]*2, [[8,9]]*2],
                book_ms=[[[2,3]]*4, [[6,7]]*4], templates=[109917,109937,50146,2137],
                materials=[[[1600+i, 550-i] for i in range(5)], [[4100+i, 600-i] for i in range(8)]],
                distinct_listing_counts=[13]*3, exact_matches=[[1]*13]*2,
                books=[books,deepcopy(books)], cny_per_usd='7')


class Pool(unittest.TestCase):
    def test_superset(self):
        d = sample()
        r = audit(d)
        for key, expected in [('fixed8', comb(5, 2)), ('any10', comb(13, 10))]:
            groups = r['pools'][key]
            self.assertEqual(sum(v['count'] for v in groups.values()), expected)
            self.assertEqual(sum(v['possible_ft'] for v in groups.values()), expected)
            for g, row in groups.items():
                cheapest = sum(sorted(p for _, p in d['materials'][0])[:10-g])
                cheapest += sum(sorted(p for _, p in d['materials'][1])[:g])
                if key == 'any10':
                    self.assertEqual(row['min_cents'], cheapest)
                else:
                    self.assertGreater(row['min_cents'], cheapest)
        self.assertFalse(r['locked'])
        self.assertIsNone(r['net_ev_usd'])

    def test_brute_force(self):
        d = sample()
        d['books'][0][2][3][1] = d['books'][1][2][3][1] = 8750
        r = audit(d)['scenarios']['all_rows']
        for key in ('fixed8', 'any10'):
            scores = []
            for chosen in combinations(range(13), 10):
                if key == 'fixed8' and not {0, 1, 5, 6, 7, 8, 9, 10} <= set(chosen):
                    continue
                rows = sum(d['materials'], [])
                ev = sum(d['books'][0][j][3][1] for i in chosen for j in
                         ((2, 3) if i < 5 else (0, 1)))/14000
                scores.append(ev-float(cost(sum(rows[i][1] for i in chosen))))
            self.assertAlmostEqual(max(scores), r[key]['best_stage_upper_usd'], places=6)

    def test_ties_and_loss(self):
        d = sample()
        s = audit(d)['scenarios']
        self.assertEqual(s['unique_qty_price_only']['rows'], [5]*4)
        self.assertLess(s['unique_qty_price_only']['any10']['best_stage_upper_usd'],
                        s['all_rows']['any10']['best_stage_upper_usd'])
        for books in d['books']:
            books[0].pop()
            books[0][0][0] = 100
        s = audit(d)['scenarios']
        self.assertTrue(s['unique_qty_price_only']['any10']['depth_impossible'])
        self.assertFalse(s['all_rows']['any10']['depth_impossible'])

    def test_exact_threshold(self):
        groups = {6: dict(min_cents=6000)}
        books = [[45000]*5]*4
        price = cost(6000)
        edge = 450/(price-1)
        self.assertFalse(limits(groups, books, edge)['stage_excluded'])
        self.assertTrue(limits(groups, books, edge+F(1,10**10))['stage_excluded'])
        self.assertFalse(limits(groups, books, 450/(price+1))['strict_excluded'])
        self.assertTrue(limits(groups, books, 450/price)['strict_excluded'])

    def test_unreachable_still_in_bound(self):
        d = sample()
        d['materials'][0] = [[3750+i, 510] for i in range(5)]
        r = audit(d)
        self.assertEqual(r['pools']['any10'][5]['possible_ft'], 0)
        self.assertEqual(r['pools']['any10'][5]['count'], comb(8, 5))
        self.assertTrue(r['scenarios']['all_rows']['any10']['stage_excluded'])

    def test_reject(self):
        for mode in ('gap', 'time', 'id', 'repeat', 'quantity', 'order', 'template', 'wear'):
            d = sample()
            if mode == 'gap':
                d['book_ms'][0][0][0] = 1
            if mode == 'time':
                d['material_ms'][2][0][1] = 30001
            if mode == 'id':
                d['exact_matches'][1][-1] = 0
            if mode == 'repeat':
                d['books'][1][0][0][1] += 1
            if mode == 'quantity':
                for b in d['books']:
                    b[0][1][0] = 0
            if mode == 'order':
                for b in d['books']:
                    b[1].reverse()
            if mode == 'template':
                d['templates'].reverse()
            if mode == 'wear':
                d['materials'][0][0][0] = 3800
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                audit(d)
