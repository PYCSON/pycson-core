"""Offline tests. No market credentials, fixtures, or network required."""
from dataclasses import replace
from itertools import combinations, product
import unittest

import capture1612 as c


class Capture(unittest.TestCase):
    def setUp(self):
        g,b = c.e.T.G,c.e.T.B
        self.mix = {g:6,b:4}
        self.groups = {g:(.19,.30,('u','v')),b:(.19,.30,('s','t'))}
        scope = {c.P90.split(' (')[0]:g,c.FT.split(' (')[0]:b}
        schema = {n:(0.,.75 if v==g else 1.) for n,v in scope.items()}
        raw = [[n,format(.17+.021*j,'.7f'),8-.15*j,'ECO' if j>2 else 'LIS']
               for n,count in ((c.P90,7),(c.FT,5)) for j in range(count)]
        self.rows = c.e.old.v.intake(raw,scope,schema,{'ECO','LIS'})
        self.prices = {c.P90:4000,c.FT:4300}
        self.offers = {n:{k:100.-k for k in range(5)} for n in 'uvst'}

    def test_quote_only(self):
        q=c.Panel(self.rows,'eco_samples')
        a=q.solve(self.mix,self.groups,0)
        b=c.e.cheapest(self.rows,self.mix,self.groups)
        self.assertAlmostEqual(a[0]['cost'],b[0]['cost'])
        self.assertEqual(a[0]['fills'],0)

    def test_no_mirror_double_spend(self):
        short=self.rows[2:]
        panel=c.Panel(short+[replace(short[0],source='ECO')],'pooled_samples')
        self.assertIsNone(panel.solve(self.mix,self.groups,10))

    def test_bid_limits_against_enumeration(self):
        p=c.Panel(self.rows,'pooled_samples',self.prices,outside=1)
        for k in [0,1,3]:
            best=float('inf')
            for l,r in product(combinations(self.rows[:7],6),combinations(self.rows[7:],4)):
                xs=l+r
                if sum(x.wear+x.uncertainty for x in xs)>=3.:
                    continue
                if sum(x.wear-x.uncertainty for x in xs)<1.9:
                    continue
                for t in range(k+1):
                    for subs in combinations(xs,t):
                        if sum(x.source!='ECO' for x in subs)>1:
                            continue
                        face=sum((self.prices[x.title]+1)/100/c.e.FX if x in subs
                                 else x.face_usd for x in xs)
                        best=min(best,face*c.r.RATE)
            z=p.solve(self.mix,self.groups,k)[0]
            self.assertAlmostEqual(best,z['cost'])
            self.assertLessEqual(p.lower_cost(self.mix,self.groups,k),best+1e-8)
            self.assertLessEqual(sum(z['outside_templates'].values()),1)

    def test_missing_fourth_after_removal(self):
        offers={n:{i:x for i,x in row.items() if i!=4} for n,row in self.offers.items()}
        z=c.limits(self.mix,self.groups,offers)
        self.assertIsNone(z['cap4'])
        self.assertFalse(c.annotate(dict(cost=1.),z)['pass4'])
        del offers['u'][0]
        self.assertIsNone(c.limits(self.mix,self.groups,offers))

    def test_caps_under_common_drop(self):
        z=c.limits(self.mix,self.groups,self.offers)
        self.assertEqual(z['drops'],5)
        self.assertAlmostEqual(z['worst'][1],97*.99-.35)
        self.assertAlmostEqual(z['cap4'],96*.99-.35)
        self.assertTrue(c.annotate(dict(cost=z['cap4']-.01),z)['pass4'])
        self.assertFalse(c.annotate(dict(cost=z['cap4']+.01),z)['pass4'])
        self.assertFalse(c.annotate(dict(cost=z['cap3']+.01),z)['pass3'])

    def test_reject_pair_alias(self):
        x=self.rows[0]
        with self.assertRaises(ValueError):
            c.complement(self.rows,[x,replace(x,source='ECO')])

    def test_held_rebalance(self):
        held=self.rows[:2]
        rows=c.complement(self.rows+[replace(held[1],source='ECO')],held)
        self.assertEqual(len(rows),10)
        p=c.Panel(rows,'eco_samples')
        z,chosen=p.solve(self.mix,self.groups,4,.37)
        self.assertEqual(len(chosen),8)
        self.assertFalse(list(c.e.old.s.conflicts(held+chosen)))
        self.assertLess(z['mean_range'][1],.30)
        self.assertGreaterEqual(z['mean_range'][0],.19)
        self.assertIsNone(p.solve(self.mix,self.groups,4,.75))

    def test_ineligible_inputs(self):
        for opts in (dict(outside=-1),dict(premium=1.5),dict(prices={c.P90:0})):
            with self.assertRaises(ValueError):
                c.Panel(self.rows,'pooled_samples',**opts)
        with self.assertRaises(ValueError):
            c.Panel([replace(self.rows[0],marked=True)],'eco_samples')
        with self.assertRaises(ValueError):
            c.Panel(self.rows,'eco_samples').solve(self.mix,self.groups,11)

    def test_hold_and_fx(self):
        self.assertAlmostEqual(c.cost_at(c.e.FX,7),c.e.FX*1.02*(1+.05*21/365))
        self.assertGreater(c.cost_at(100,30),c.cost_at(100,7))

    def test_no_depth_inference(self):
        p=c.Panel(self.rows,'eco_samples')
        self.assertIsNone(c.limits(self.mix,self.groups,{}))
        self.assertFalse(c.limits(self.mix,self.groups,{'u':self.offers['u']}))
        self.assertLessEqual(p.bound(self.mix,1),p.bound(self.mix,0))


if __name__=='__main__':
    unittest.main()
