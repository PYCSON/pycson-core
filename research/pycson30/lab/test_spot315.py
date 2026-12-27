"""Synthetic regression tests for spot315. No live data."""
import unittest
from itertools import combinations,product
from dataclasses import replace

import spot315 as s
c,e=s.c,s.e


class Tests(unittest.TestCase):
    def setUp(self):
        self.g,self.b=e.T.G,e.T.B
        self.mix={self.g:8,self.b:2}
        self.gs={self.g:(.215,.299,('a','b')),self.b:(.16,.299,('c','d'))}
        names={c.P90.split(' (')[0]:self.g,c.FT.split(' (')[0]:self.b}
        schema={n:(0.,.75 if g==self.g else 1.) for n,g in names.items()}
        raw=[[t,format(.155+.015*j,'.7f'),base-.1*j,'ECO']
             for t,count,base in [(c.P90,9,8.),(c.FT,3,14.)] for j in range(count)]
        self.x=e.old.v.intake(raw,names,schema,{'ECO'})
        self.gate=dict(ordinary=[86.,85.,84.],worst=[85.,84.,83.],
                       cap3=84.-c.EPS,cap4=83.)

    def all_costs(self,k):
        for a,b in product(combinations(self.x[:9],8),combinations(self.x[9:],2)):
            xs=a+b
            if sum(x.wear+x.uncertainty for x in xs)>=2.99:
                continue
            if sum(x.wear-x.uncertainty for x in xs)<2.15:
                continue
            for sub in combinations(xs,k):
                ordinary=sum(x.face_usd for x in xs if x not in sub)
                ref=sum(min(y.face_usd for y in self.x if y.title==x.title) for x in sub)
                yield ordinary*c.r.RATE,ref*c.r.RATE

    def test_spot_vs_enumeration(self):
        p=s.Spot(self.x)
        for k in range(3):
            costs=list(self.all_costs(k))
            for f in [0.,.75,1.]:
                p.price(f)
                brute=min(a+f*b for a,b in costs)
                self.assertLessEqual(p.lower_cost(self.mix,self.gs,k),brute+1e-8)
                self.assertAlmostEqual(p.solve(self.mix,self.gs,k)[0]['cost'],brute)

    def test_boundary_vs_enumeration(self):
        for k,rank in product([1,2],[3,4]):
            panel=s.Spot(self.x)
            z=s.threshold(panel,[(self.mix,self.gs,self.gate)],k,rank)
            cap=self.gate['cap'+str(rank)]
            f=max((cap-a)/b for a,b in self.all_costs(k))
            self.assertAlmostEqual(z['discount'],1-f)
            self.assertAlmostEqual(z['boundary']['slack'],0.)
            self.assertEqual(sum(z['boundary']['targets'].values()),k)

    def test_no_overlapping_mirror(self):
        small=self.x[2:]+[replace(self.x[2],source='LIS')]
        p=s.Spot(small)
        p.price(.7)
        self.assertIsNone(p.solve(self.mix,self.gs,2))
        self.assertIsNone(s.fit_eight(small,.215,.299,.33))

    def test_eight_box(self):
        full=s.fit_eight(self.x,.215,.299,.36)
        relaxed=s.fit_eight(self.x,0,.299,.3)
        self.assertLessEqual(relaxed[0],full[0]+1e-8)
        self.assertGreater(full[1],.36)
        self.assertEqual(sum(full[2].values()),8)
        with self.assertRaises(ValueError):
            s.fit_eight(self.x,.215,.299,.29)

    def test_ladder_not_quantity(self):
        raw=[[1,2,80,False],[2,1,99,True],[1,1,78,False],[3,2,75,False]]
        self.assertEqual(s.verified_ladder(raw),[80,75])
        q=s.compare_cash(self.gate,[80,75,73,72,71],60)
        self.assertIsNone(q['worst'][1])
        self.assertIsNotNone(q['ordinary'][1])

    def test_withdrawal_and_removal(self):
        z=s.compare_cash(self.gate,[85,82,79,79,76,76],60)
        q=z['worst'][1]
        self.assertAlmostEqual(q['sell_joint'],e.eco_net(152)*.99)
        self.assertAlmostEqual(q['sell_split'],2*e.eco_net(76)*.99)
        self.assertAlmostEqual(q['delta_split']-q['delta_joint'],.99)
        self.assertAlmostEqual(q['craft_before_pair'],83-60*c.r.RATE)
        self.assertAlmostEqual(z['ordinary'][0]['sell_split'],2*e.eco_net(79)*.99)

    def test_cannot_pay_at_any_price(self):
        z=s.threshold(s.Spot(self.x),[(self.mix,self.gs,dict(self.gate,cap4=5.))],2)
        self.assertTrue(z['no_feasible_price'])

    def test_price_or_scope_invalid(self):
        p=s.Spot(self.x)
        for f in [-.01,1.1,float('nan')]:
            with self.assertRaises(ValueError):
                p.price(f)
        with self.assertRaises(ValueError):
            p.best([],3)
        with self.assertRaises(ValueError):
            s.curve(self.x,[],[100]*6)


if __name__=='__main__':
    unittest.main()
