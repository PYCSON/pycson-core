"""Independent tests of the pair envelope and fee treatment."""
from dataclasses import replace
from itertools import combinations
import unittest
from test_cross3322 import fixture
import pulse_audit315 as a


class PulseAudit(unittest.TestCase):
    def setUp(self):
        self.d=fixture()
        self.rows,self.flags,self.book,_=a.prepare(self.d)

    def test_known_fee_once(self):
        z=a.audit(self.d)
        r=z['results']['3322']['observed']
        expected=a.p.e.expense({'W':50},.2)
        self.assertAlmostEqual(r['cost'],expected)
        self.assertAlmostEqual(r['net'][2],55*a.s.C.sell-expected)
        r=z['paired']['budgets']['base6']['pair20']
        self.assertAlmostEqual(r['cost'],a.p.e.expense({'W':40*.94+10*.8},.2))

    def test_missing_order_stops(self):
        self.d['book'][next(iter(self.book))]=[50,49,48]
        with self.assertRaises(ValueError):
            a.prepare(self.d)

    def test_no_hidden_wallet(self):
        self.d['market_calls']=2
        with self.assertRaises(ValueError):
            a.prepare(self.d)

    def test_duplicate_denied(self):
        with self.assertRaises(ValueError):
            a.envelope(self.rows+[self.rows[0]],set(),self.book)

    def test_optimistic_reuse_blocked(self):
        prior={n:[60.,53.,51.,50.] for n in self.book}
        stress=a.adverse(self.book,prior)
        for n in self.book:
            self.assertEqual(stress[n],[59.,53.,51.,50.])
        prior.popitem()
        with self.assertRaises(ValueError):
            a.adverse(self.book,prior)

    def test_lower_boundary_fallback(self):
        # The relaxed solution is cheap but below the minimum mean.
        # One pricier, higher-wear item is initially dominated.
        sample=[replace(x,wear=.21) for x in self.rows]
        sample.append(replace(sample[0],raw=.34,wear=.34,face=6.,face_usd=6.))
        points,stats=a.envelope(sample,set(),self.book)
        self.assertEqual(stats['full_fallbacks'],1)
        self.assertAlmostEqual(points[0].eight,41.)

    def test_fixed_pairs_agree_with_direct_search(self):
        sample=self.rows.copy()
        for i,x in enumerate(self.rows):
            w=.185+i*.013
            price=4.3+i*.1
            sample.append(replace(x,raw=w,wear=w,face=price,face_usd=price))
        # Independently solve each full problem with the two quotes fixed.
        pair=[x for x in sample if x.group==a.t.B]
        base=[x for x in sample if x.group!=a.t.B]
        expect=[]
        for x,y in combinations(pair,2):
            z=a.c.price(base,[],self.book,fixed=[x,y],observation_day=x.day)
            if z:
                expect.append((x.wear+y.wear,x.face+y.face,z[0]['eight']/a.s.C.buy))
        points,_=a.envelope(sample,set(pair),self.book)
        self.assertEqual(len(points),len(expect))
        for pt,values in zip(points,sorted(expect)):
            self.assertEqual(pt.flagged,2)
            for v,w in zip((pt.wear,pt.pair,pt.eight),values):
                self.assertAlmostEqual(v,w)

    def test_no_pair_no_decision(self):
        points,stats=a.envelope(self.rows[:-1],self.flags,self.book)
        self.assertFalse(points)
        self.assertEqual(stats['pairs'],0)
        self.assertIsNone(a.budgets(points,self.book,0))

    def test_second_guard_and_variable_extra(self):
        fixed=a.Point(.4,10.,40.,0,6.)
        book={k:[60.,55.,55.,50.] for k in self.book}
        b=a.budgets([fixed],book,.2)['lowest_bill']
        for v,target in zip(b['pair_face_limit'],(55*a.s.C.sell-1,50*a.s.C.sell)):
            self.assertAlmostEqual(a.p.e.expense({'W':v+40},.2),target)

    def test_single_discount_uses_only_larger_fowl(self):
        fixed=a.Point(.4,20.,40.,0,13.)
        info=a.budgets([fixed],self.book,.2)
        for limit,rate in zip(info['lowest_bill']['pair_face_limit'],info['minimum_single_fowl_cut']):
            self.assertAlmostEqual(limit,20-13*rate)
