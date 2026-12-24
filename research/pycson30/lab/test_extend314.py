import unittest
from itertools import combinations
from fractions import Fraction
import numpy as np
import paired314 as p
import surface314 as s
from verify_focus314 import exact
import target314 as m


class ProofChecks(unittest.TestCase):
    def test_cheap_pair(self):
        # Compare the slope DP with exhaustive choices (including which two get discounts).
        rows={i:p.ro.Row('A' if i<6 else 'B',i,.51+.2*i,.24+.02*i) for i in range(12)}
        index={g:[p.ro.Region(g,.22,.37,(g+'a',g+'b'))] for g in 'AB'}
        book={k:[21,20,19] for k in ['Aa','Ab','Ba','Bb']}
        upper=p.half_bound(rows,book,index)
        witness=[]
        for group in combinations(rows.values(),10):
            if .22<sum(x.wear for x in group)/10<.37:
                ask=sum(x.price for x in group)
                best=min(ask-(x.price+y.price)/2 for x,y in combinations(group,2))
                witness.append(19*s.c.SELL-p.ro.cost(best,0))
        self.assertGreaterEqual(upper,max(witness)-1e-8)
        self.assertLess(upper-max(witness),.001)
        free=p.gifted(rows,book,index)
        self.assertTrue(all(x[0]<=y[0] for x,y in zip(free,free[1:])))
        self.assertGreaterEqual(free[2][0],upper)

    def test_dominance_both_directions(self):
        rng=np.random.default_rng(3148)
        rows=rng.random((120,3))
        rows[30:,1]=np.inf
        curves=s.curves(rows)
        for j,prices in enumerate([rows[:,0],rows[:,1],np.min(rows[:,:2],axis=1)]):
            want=np.sort(s.c.BUY*prices+s.SLOPES[:,None]*rows[:,2],axis=-1)[:,:6]
            np.testing.assert_allclose(np.sort(curves[j],axis=-1),want)

    def test_exact_wear_edge(self):
        out={'g':[('a',Fraction(0),Fraction(100))]}
        for cut,name in zip([7,15,38,45],s.ab.GRADES[1:]):
            n='a ('+name+')'
            self.assertEqual([n],s.outputs_at(out,{n:19000},Fraction(cut,100))['g'][2])

    def test_two_platform_milp(self):
        profile=m.PROFILES['weave']
        selected=[('Shattered Web' if j<6 else 'Fracture',j,z,
                   (.1 if (j==0)==(z=='Market') else 2.),.56,'demo')
                  for j in range(11) for z in ['W','Market']]
        sol=m.plan(selected,profile['allocation'],*m.limits(profile),budget=1000000)
        self.assertTrue(sol['complete'])
        self.assertAlmostEqual(exact(selected,profile),sol['cost'])


if __name__=='__main__':
    unittest.main()
