"""Exhaustive cross checks of small multi-site examples. No network."""
from itertools import combinations,product
from collections import Counter
from unittest import TestCase
import bridge314 as br
import sparse314 as sp


class Sparse(TestCase):
    def setUp(self):
        self.book = {s+j:[40.,39.,38.] for s in sp.GROUPS for j in '01'}
        self.rows = [(s,str(i),'W',3.+i*.03,.29) for i,s in enumerate('MMMMMMZZZZZ')]
        self.rows += [('M','3','Market',1.9,.29),('Z','7','Market',2.51,.29),
                      ('Z','6','Market',3.16,.29)]

    def brute(self,k,cut=0.,limit=None):
        _,flags = sp.anomalies(self.rows)
        best=-1e9
        for basket in combinations(self.rows,10):
            if len({x[1] for x in basket})!=10:
                continue
            if limit is not None and sum(x[1:3] in flags for x in basket)>limit:
                continue
            for selected in combinations(range(10),k):
                money = Counter()
                for j,(_,_,v,p,_) in enumerate(basket):
                    money[v]+=p*(1-cut if j in selected else 1.)
                ceiling=min(38*br.c.SELL,39*br.c.SELL-1)
                best=max(best,ceiling-.99-sum(br.venue_cost(p) for p in money.values()))
        return best

    def test_sparse_spend_and_limits(self):
        matched,flags = sp.anomalies(self.rows)
        self.assertEqual((matched,len(flags)),(3,2))
        for k in range(4):
            plan = br.optimize(self.rows,self.book,slots=k,discount=.44)
            self.assertAlmostEqual(plan['margin'],self.brute(k,.44))
            limited = br.optimize(self.rows,self.book,flagged=flags,limit=k)
            self.assertAlmostEqual(limited['margin'],self.brute(0,limit=k))

    def test_new_ideal_bounds(self):
        out=sp.free_upper(self.rows,self.book,0)
        for k in range(1,4):
            self.assertGreaterEqual(out[k]['margin']+1e-7,self.brute(k,1.))
