"""Independent small exhaustive oracles for the two research bounds."""
from itertools import combinations
import unittest

import numpy as np
import bound317 as b
import conditional315 as core
import limit317 as q
import test_conditional315 as fixture


class LimitTest(unittest.TestCase):
    def test_maximum_dominates_ten(self):
        rng=np.random.default_rng(7513)
        slopes=b.SLOPES
        for _ in range(12):
            price=rng.uniform(3,7,14)
            norm=rng.uniform(.12,.78,14)
            income=np.array([4.9]*7+[5.4]*7)
            scores=[]
            for idx in combinations(range(14),10):
                if .39<=norm[list(idx)].mean()<.52:
                    scores.append((income-price)[list(idx)].sum()-.35)
            v=price+slopes[:,None]*norm
            ceiling=b.maximum({'a':v[:,:7],'b':v[:,7:]},{'a':4.9,'b':5.4},.39,.52)
            if scores:
                self.assertGreaterEqual(ceiling+1e-10,max(scores))
            self.assertLessEqual(ceiling,sum(sorted(income-price)[-10:])-.35+1e-10)

    def test_k_limits(self):
        test=fixture.TestSolver('test_free_mix_by_enumeration')
        test.setUp()
        l,h,groups,book=test.t
        t=(l,h,groups,{n:[(x+6,s) for x,s in line] for n,line in book.items()})
        for k in (1,2):
            for joint in (True,False):
                opts=[]
                for xs in combinations(test.rows,10):
                    if sum(x.wear+x.uncertainty for x in xs)>=10*h:
                        continue
                    g=sum(x.group==core.GA for x in xs)
                    net=[((10-g)*(95-2*j)+g*(94-2*j))*.99/20-.35 for j in (2,3,4)]
                    budget=min(net[0]-1,net[1]-core.c.EPS,net[2]) if joint else net[1]
                    cost=sorted((x.face_usd*core.f.r.RATE for x in xs),reverse=True)
                    opts.append((sum(cost)-budget)/sum(cost[:k]))
                expected=min(opts)
                result=q.target(test.rows,[t],k,joint,initial=.96)
                self.assertGreater(expected,0)
                self.assertAlmostEqual(result['reduction'],expected)
                self.assertAlmostEqual(result['combined_target'],(1-expected)*result['price_before'])
                self.assertIsNone(q.target(test.rows,[t],k,joint,initial=expected/2))


if __name__=='__main__':
    unittest.main()
