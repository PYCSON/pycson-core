import unittest
from fractions import Fraction as F
from itertools import product
from random import Random

from depth_gap import audit, bounds, possible, solo, upper, support
from test_display_pool import sample


class RankGap(unittest.TestCase):
    def test_shifts_against_direct_insertion(self):
        rng = Random(21)
        for _ in range(400):
            b = [sorted([rng.randrange(1, 1000) for _ in range(7)], reverse=True) for _ in range(4)]
            k = [rng.randrange(6) for _ in b]
            w = [7, 7, 3, 3]
            actual = upper(b, w, k, F(7), F(25))
            arr = [sorted(x+[100000]*n, reverse=True) for x, n in zip(b, k)]
            for col, val in enumerate(actual, 2):
                if any(row[col] == 100000 for row in arr):
                    self.assertIsNone(val)
                else:
                    self.assertEqual(val, F(sum(x[col]*y for x, y in zip(arr, w)), 14000)-25)

    def test_strict_equality(self):
        self.assertTrue(possible([None, -1, None], True))
        self.assertFalse(possible([1, 0, 0], False))
        self.assertTrue(possible([1, F(1, 10000), 0], False))
        b = [[10000]*5]*4
        r = solo(b, [8, 8, 2, 2], F(5), F(20), 3)
        self.assertEqual([x['required_fen'] for x in r['strict']], [15000, 10001, 10000])

    def test_multiplicity_not_units(self):
        d = sample()
        a = audit(d)
        for books in d['books']:
            for b in books:
                for row in b:
                    row[0] = 999
        self.assertEqual(a, audit(d))
        self.assertEqual(a['eligible_windows'], 0)
        self.assertIsNone(a['net_ev'])
        self.assertFalse(a['locked'])

    def test_tied_rows_are_not_independent_evidence(self):
        d = sample()
        a = audit(d)
        self.assertEqual(a['class_counts'], [6]*4)
        for group in a['groups']:
            for mode in ('stage', 'strict', 'stress'):
                self.assertGreaterEqual(group['unique_class_lower'][mode], group[mode]['min_changes'])
        for row in d['books']:
            row[0][1][0] = 2
        self.assertEqual(audit(d)['class_counts'], [7, 6, 6, 6])
        for row in d['books']:
            row[0] = [[1, 100]]*5
        self.assertIsNone(audit(d)['groups'][0]['unique_class_lower'])

    def test_not_eligible(self):
        for key in ('pins', 'count', 'price', 'gap', 'duplicate'):
            d = sample()
            if key == 'pins':
                d['pins'] = [0]*8
            elif key == 'count':
                for b in d['books']:
                    del b[0][4:]
            elif key == 'price':
                d['books'][1][1][2][1] -= 1
            elif key == 'gap':
                d['book_ms'][0][1][0] = 1
            else:
                d['exact_matches'][0][0] = 2
            with self.subTest(key=key), self.assertRaises(ValueError):
                audit(d)

    def test_no_substitute(self):
        d = sample()
        for row in d['materials'][0]:
            row[0] += 2100
        for row in d["materials"][1]:
            row[0] += 300
        self.assertEqual(audit(d)['protected_pairs'], 0)

    def test_support_penny(self):
        b = [[10000, 9900, 9900, 9600, 9000]]*4
        w, k = [8, 8, 2, 2], (0, 1, 1, 1)
        s = support(b, w, F(5), F('20.55'), k)
        self.assertEqual(s['necessary'][1]['spare'], 0)
        for j, info in enumerate(s['necessary']):
            natural = [row[3-shift] for row, shift in zip(b, k)]
            for delta in (0, -1):
                natural[j] = info['minimum_fen']+delta
                self.assertEqual(F(sum(x*p for x,p in zip(w,natural)), 10000) >= F('19.55'), delta==0)

    def test_minimum_against_enumeration(self):
        b = [[12000, 10000, 8800, 8000, 6000]]*4
        for cents in (900, 1300, 1500, 2100):
            result = bounds(b, 7, cents, F(7))
            for mode in ('stage', 'strict', 'stress'):
                spend = (F(cents,100)*F('1.039')+F('.35'))*(1+F('.7')/365)
                if mode == 'stress':
                    spend *= F('1.01')
                expected = []
                for n in range(6):
                    for picks in product(range(4), repeat=n):
                        k = tuple(picks.count(i) for i in range(4))
                        arr = [[10**7]*x+y for x,y in zip(k,b)]
                        a,c,e = [F(sum(row[i]*w for row,w in zip(arr,(7,7,3,3))),14000)-spend
                                 for i in [2,3,4]]
                        if (c>=-1 if mode=='stage' else a>=1 and c>0 and e>=0):
                            expected.append(k)
                    if expected:
                        break
                self.assertEqual(set(result[mode]['allocations']), set(expected))
                self.assertEqual(result[mode]['min_changes'], n)
