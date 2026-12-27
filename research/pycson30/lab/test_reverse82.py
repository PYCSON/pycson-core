"""Offline independent oracles for joint procurement and exit stress."""
from itertools import combinations, product
from unittest import TestCase
import reverse82 as a


class TestReverse(TestCase):
    def setUp(self):
        self.b = {a.CS:(.301,.535,('a','b')), a.SP:(.334,.542,('c','d'))}
        self.book = {n:[(base-j,'ECO') for j in range(6)]
                     for n,base in zip('abcd',[55.,50.,80.,60.])}
        self.g = a.gate(a.PAIR, self.b, self.book)
        self.opt = [(a.PAIR, self.b, self.g)]

    def inputs(self, count, start=.16, price=4.):
        rows = [[a.AUG,format(start+.002*i,'.8f'),price+i*.01,'Land']
                for i in range(count)]
        name = a.AUG.split(' (')[0]
        return a.e.old.v.intake(rows,{name:a.CS},{name:(0.,.4)},{'Land'})

    def test_gate_vs_all_deletions(self):
        cases = []
        for bits in product([0,1], repeat=4):
            ladder = {n:self.book[n][j:] for n,j in zip('abcd',bits)}
            cases.append(a.e.score(a.PAIR,self.b,ladder,1.,a.e.LOSS,a.e.EXTRA))
        self.assertTrue(all(x['eligible'] for x in cases))
        self.assertAlmostEqual(self.g['peak'],max(x['peak'] for x in cases))
        for j in range(3):
            self.assertAlmostEqual(self.g['worst'][j],1+min(x['net'][j] for x in cases))

    def test_mixed_peak_may_be_worse_than_both_endpoints(self):
        d = {n:[(v, 'ECO') for v in [100,100,100,60,60]] for n in 'abcd'}
        self.assertIsNone(a.gate(a.PAIR,self.b,d))

    def test_depth_and_floor_fail_closed(self):
        for q in [[], self.book['a'][:4], [(12.,'ECO')]*6]:
            self.assertIsNone(a.gate(a.PAIR,self.b,dict(self.book,a=q)))
        with self.assertRaises(ValueError):
            a.gate(a.PAIR,self.b,dict(self.book,a=self.book['a'][::-1]))

    def test_residual_exact_vs_enumeration(self):
        rows = self.inputs(11, .175)
        rows.append(self.inputs(1,.175,1.)[0])
        p = a.Residual(rows,2,69.)
        n = p.need(a.PAIR, self.b)
        regular = []
        for take in combinations(rows,8):
            if len(set(x.raw for x in take)) != 8:
                continue
            high = sum(x.wear+x.uncertainty for x in take)+.90/.56
            if high < 5.35:
                regular.append(sum(x.face_usd for x in take))
        z, take = p.fit(n)
        self.assertAlmostEqual(z['remainder_cny'],min(regular)*a.e.FX)
        self.assertLessEqual(n[-1],z['cost']+1e-8)
        self.assertEqual(len(take),8)
        self.assertEqual(p.best(self.opt)['gate4'][1]['conditional_units'],2)

    def test_full_interval_blocks_favourable_endpoint(self):
        rows = self.inputs(8,.185)
        self.assertFalse(a.Residual(rows,2,68.).best(self.opt))
        self.assertTrue(a.Residual(rows,2,68.,(.38,.381)).best(self.opt))
        with self.assertRaises(ValueError):
            a.Residual(rows,2,68.,(.38,.451))

    def test_missing_ninth_or_eighth_item(self):
        self.assertFalse(a.Residual(self.inputs(8),1,68.).best(self.opt))
        self.assertFalse(a.Residual(self.inputs(7),2,68.).best(self.opt))
        self.assertFalse(a.Residual(self.inputs(10),0,68.).best(self.opt))

    def test_disjoint_and_minimax_vs_all_splits(self):
        rows = self.inputs(16)
        z = a.joint(rows+rows,self.b,self.g,self.book,68.)
        self.assertEqual(z['components']['retained'],16)
        self.assertTrue(z['three']['infeasible'])
        total = sum(x.face_usd for x in rows)
        bills = (sum(x.face_usd for x in t) for t in combinations(rows,8))
        self.assertAlmostEqual(max(p['remainder_cny'] for p in z['plans']),
                               a.e.FX*min(max(b,total-b) for b in bills))
        for q in (3,4):
            self.assertAlmostEqual(z['shared_q'+str(q)]['depth_cost'],
                                   (2*.4**2+2*.1**2)*(1-a.e.LOSS))
        self.assertNotIn('plans',a.joint(rows[:-1]*2,self.b,self.g,self.book,68.))

    def test_no_sixth_order(self):
        z = a.joint(self.inputs(16),self.b,self.g,dict(self.book,a=self.book['a'][:5]),68.)
        self.assertIsNone(z['shared_q4'])
        self.assertIsNotNone(z['shared_q3'])

    def test_three_floor_relaxes_partition(self):
        rows=self.inputs(24,.151)
        z=a.joint(rows+rows,self.b,self.g,self.book,68.)
        self.assertAlmostEqual(z['three']['mean_floor_cny'],sum(x.face_usd for x in rows)*a.e.FX/3)
