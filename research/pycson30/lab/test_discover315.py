import unittest
import math
import numpy as np
import discover315 as d
import engine315 as e


class Screen(unittest.TestCase):
    def test_policy(self):
        for name in ('Prisma 2','Arabesque','Shattered Web','Danger Zone','Gallery','Spy Tech'):
            self.assertIn(name,d.OMIT)
        self.assertFalse(set(e.profile('fowl')['allocation']) & set(e.profile('djinn')['allocation']))
        self.assertEqual(len(set(e.profile('xiang')['outputs']) & set(e.profile('djinn')['outputs'])),4)

    def test_bins(self):
        a={'x':[(4,5,.201,'a'),(5,4,.205,'a'),(2,4,.21,'a'),(1,2,.202,'b')]}
        self.assertEqual(d.supported(a),{'x':[('a',4,.201,.205,'Market')]})
        self.assertEqual(d.supported({'x':a['x'][2:]}),{})

    def test_fee(self):
        for paid in ([3.],[6.,4.],[11.1,2.47],[5.,50.]):
            self.assertAlmostEqual(d.C.cost(paid),e.expense(dict(enumerate(paid))))
        self.assertAlmostEqual(d.C.sell,e.SELL)

    def test_placement(self):
        rows={'a':[(1.+j/100,math.inf,.32+j*.001,'m') for j in range(10)]}
        src=dict(d.cs.prices(rows,'pooled_bound'))
        new={'a':[('m',2.,.27,.28,'W')]}
        book={'o1':[20.],'o2':[20.]}
        value={'a':2*d.C.sell/d.C.buy}
        n=len(d.S)
        def case(lo,hi,peak=None):
            w=(1e5,lo,hi,{'a':list(book)},value,np.full(n,1e5),np.full(n,-1e6),np.full(n,-1e6))
            return d.resolve(w,rows,src,new,book,2,.8,0,peak=peak)
        self.assertIsNone(case(.15,.25))
        self.assertIsNone(case(.28,.34,.45))
        ok=case(.28,.34,.5)
        self.assertEqual(len(ok['hypothetical']),2)
        self.assertEqual(ok['other'],{'m':8})
        self.assertAlmostEqual(ok['paid']['W'],8.28+3.2)
