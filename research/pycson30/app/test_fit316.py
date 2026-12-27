import random
import unittest
from collections import Counter
from itertools import combinations
from unittest.mock import patch

import fit316 as f
import desk315 as d315


def title(group):
    grade = 'Well-Worn' if group == 'Gallery' else 'Field-Tested'
    return next(n for n, (g, *_) in f.P['inputs'].items() if g == group and grade in n)


def rows(mix):
    return [[title(g), 'W', (.4 if g in f.G55 else .25)*f.P['inputs'][title(g)][2]
             + i*.0001, 4.] for g, count in mix.items() for i in range(count)]


def book(groups):
    return {n: [80, 75, 70, 65, 61] for n, (g, *_) in f.P['outputs'].items() if g in groups}


class FitTests(unittest.TestCase):
    def test_six_group_screen_without_stock(self):
        # Every exit is deep; even a 9:1 split hits the 45% limit exactly.
        r = f.solve([], {n: [50]*5 for n in f.P['outputs']})
        self.assertEqual((r['eligible'], r['compatible']), (2997, 1215))
        self.assertIsNone(r['best'])
        self.assertEqual(f.solve(rows(f.G55), {})['eligible'], 0)

    def test_cost_depth_and_classic(self):
        r = rows(f.R1612)
        b = book(f.R1612)
        legacy = d315.Desk(f.p.prices(r), b, .23).fit()[1]
        result = f.solve(r, b, .23)
        x = result['r1612']
        self.assertEqual(x['mix'], f.R1612)
        self.assertEqual(result['best'], result['classic'])
        self.assertEqual(result['best'], x)
        self.assertEqual(x['net'], legacy['net'])
        self.assertAlmostEqual(x['margin'], legacy['margin'])
        self.assertIsNone(result['g55'])
        x = f.solve(rows(f.G55), book(f.G55), .23)['g55']
        self.assertAlmostEqual(x['cost'], .23+(.35+40*1.039)*(1+.05*14/365))
        for actual, price in zip(x['net'], (70, 65, 61)):
            self.assertAlmostEqual(actual, .99*(.98*.985*.99*price-.99)-x['cost'])

    def test_separate_third_objective(self):
        dream = f.GROUPS[0]
        mix = dict(f.G55)
        mix[dream] = 5
        b = book(mix)
        for n in b:
            if f.P['outputs'][n][0] == dream:
                b[n] = [99, 96, 95, 90, 14]
        result = f.solve(rows(mix), b)
        self.assertEqual(result['best']['mix'], f.G55)
        self.assertGreater(result['best3']['net'][1], result['best']['net'][1])
        self.assertLess(result['best3']['margin'], result['best']['margin'])

    def test_liquidity_guards_and_duplicates(self):
        r = rows(f.G55)
        b = book(f.G55)
        for ladder in ([], [80, 75, 70, 65], [80, 75, 70, 13, 12], [500, 500, 500, 65, 61]):
            b[next(iter(b))] = ladder
            self.assertIsNone(f.solve(r, b)['best'])
        self.assertIsNone(f.solve(r[:-1]+[r[0]], book(f.G55))['best'])
        self.assertIsNone(f.solve(rows({'CS20': 10}), book(f.G55))['best'])
        conflict = {'Glove': 5, 'CS20': 5}
        z = f.solve(rows(conflict), book(conflict))
        self.assertGreater(z['eligible'], 0)
        self.assertEqual(z['compatible'], 0)
        self.assertIsNone(z['best'])

    def test_guarded_edge_and_budget(self):
        d, _, s = f.GROUPS[:3]
        r = [[title(g), 'W', v+i*.00001, 3.] for g, v in ((d, .19), (s, .171)) for i in range(5)]
        b = book((d, s))
        self.assertIsNone(f.solve(r, b)['best'])
        r.append([title(d), 'W', .21, 3.50])
        self.assertAlmostEqual(f.solve(r, b)['best']['cost'], d315.bill(30500))
        with patch.object(f, 'LIMIT', 0), self.assertRaises(f.e.Budget):
            f.solve(r, b)

    def test_against_exhaustive_subsets(self):
        rng = random.Random(316)
        d, g, s, _, a, c = f.GROUPS
        for fourth in (c, g):
            groups = {d: 4, s: 4, a: 3, fourth: 3}
            b = book(groups)
            for _ in range(3):
                r = rows(groups)
                for row in r:
                    row[2] += rng.uniform(-.009, .025)
                    row[3] = rng.randint(1100, 6000)/1000
                data = f.solve(r, b)
                best = None
                for ten in combinations((f.e.item(f.P, x) for x in r), 10):
                    counts = Counter(f.P['inputs'][x.skin][0] for x in ten)
                    avg = sum(x.norm for x in ten)/d315.SCALE
                    edges = f.e.target.EDGES
                    if all(edges[k]+.0005 <= l+avg*(h-l) < edges[k+1]-.0005
                           for group, l, h, k in f.P['outputs'].values() if group in counts):
                        cost = d315.bill(sum(x.price for x in ten))
                        best = cost if best is None else min(cost, best)
                self.assertIsNotNone(best)
                self.assertAlmostEqual(best, data['best']['cost'])
                self.assertAlmostEqual(best, data['best3']['cost'])


if __name__ == '__main__':
    unittest.main()
