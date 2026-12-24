"""No market data or network required."""
from itertools import combinations
from unittest import TestCase

from bridge314 import (c, components, domestic, fingerprint, joint_upper,
                       markdown, optimize, simultaneous, union, venue_cost)


class TestBridge(TestCase):
    def setUp(self):
        self.bids = {s+j:[44.,42.,40.] for s in 'MZ' for j in '01'}
        self.rows = [(s,s+str(i),'W',3.+i*.033+(s=='Z')*.04,.31)
                     for s in 'MZ' for i in range(10)]

    def test_greedy_result_against_enumeration(self):
        # Verify independent subset, concentration, k discounts, full cost and margin.
        rows = self.rows[:6]+self.rows[10:16]
        for k in (0,2,3):
            best = -1e6
            for ten in combinations(rows,10):
                prices = sorted([r[3] for r in ten],reverse=True)
                spend = sum(prices)-sum(prices[:k])*.2
                best = max(best,c.SELL*40-.99-venue_cost(spend))
            actual = optimize(rows,self.bids,slots=k,discount=.2)
            self.assertAlmostEqual(actual['margin'],best)
            self.assertEqual(len({r[1] for r in actual['chosen']}),10)

    def test_two_and_upper(self):
        out = simultaneous(self.rows,self.bids,0,2,.2)
        self.assertEqual(len(out['plans']),2)
        total = sum(x['net3'] for x in out['plans'])
        bound = joint_upper(self.rows,self.bids,0,2,.2,t=0,u=0)
        self.assertLessEqual(total,bound)
        # Identical prices yield the same score for all feasible pairs.
        rows = [(s,i,v,3.,w) for s,i,v,p,w in self.rows]
        both = simultaneous(rows,self.bids,0,2,.2)
        one = optimize(rows,self.bids,slots=3,discount=.2)
        self.assertAlmostEqual(both['margin'],one['margin'])
        self.assertIsNone(simultaneous(rows[:-1],self.bids,0,2,.2))

    def test_float_and_venue(self):
        a = fingerprint('A (FT)',.31)
        self.assertEqual(a,fingerprint('A (FT)',.31+1e-10))
        self.assertNotEqual(a,fingerprint('B (FT)',.31))
        low = ('M',a,'W',1.,.31)
        old = ('M',a,'W',2.,.31)
        other = ('M',a,'X',.99,.31)
        self.assertEqual(len(union([low],[old,other])),2)
        result = optimize(self.rows+[low,other],self.bids,pins=[('M',a,'X',3.,.31)])
        self.assertEqual([r[3] for r in result['chosen'] if r[1]==a],[3.])
        with self.assertRaises(ValueError):
            optimize(self.rows,self.bids,pins=[low,other])

    def test_fail_closed(self):
        with self.assertRaises(ArithmeticError):
            optimize([(s,i,v,p,.12) for s,i,v,p,w in self.rows],self.bids)
        self.assertIsNone(optimize(self.rows[:9],self.bids))
        self.bids['M1'][-1] = 10.
        self.assertIsNone(optimize(self.rows,self.bids))

    def test_marks_and_cents(self):
        old = {s:[44,42,41] for s in self.bids}
        self.assertAlmostEqual(sum(components('M6 Z4',old,self.bids).values()),-c.SELL)
        res = domestic(self.rows,self.bids,0,6.71,[('M',.3,20.),('M',.32,10.)])
        self.assertGreater(res['cap_margin_min'],0)
        self.assertLess(res['next_cent_upper'],0)
        zerobp = markdown(self.rows,self.bids,0,3)
        self.assertEqual(zerobp['bp'],0)
        b = {s:[32,31,30] for s in self.bids}
        rate = markdown(self.rows,b,0,3)
        self.assertLess(rate['less_discount_upper'],0)
        self.assertGreater(rate['plan']['margin'],0)
