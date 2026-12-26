from itertools import combinations
import random
import unittest
import math

import stock315 as st
import p90_315 as p
from test_reverse315 import fixture

def receipts():
    return [dict(name=p.P90,wear=.212+v*.001,paid_usd=6.0,
                 acquired='2026-12-19T09:00:00+08:00',usable='2026-12-26T09:00:00+08:00')
            for v in range(6)]


class Checks(unittest.TestCase):
    def test_distinct(self):
        a=('x',b'1')
        x={a:(3,5,.3,'x','g')}
        y={a:(4,2,.3,'x','g')}
        pool,counts=st.collapse([x,y])
        self.assertEqual(counts,{2:1})
        self.assertEqual(len(st.offers(pool,'relaxed')),1)
        self.assertEqual(pool[a][:2],(3,2))
        with self.assertRaises(ValueError):
            st.collapse([x,{a:(2,3,.3,'x','h')}])

    def test_prices(self):
        import struct
        k=st.CN['G'][1],struct.pack('>f',.7)
        summary=st.matched([{k:(5.,6.)}], [('G','X',32.,.7),('G','Y',34.,.7)],7.)
        self.assertEqual(summary['matched'],1)
        self.assertAlmostEqual(summary['raw_delta'],1-32/35)
        self.assertAlmostEqual(summary['funded_delta'],1-32/35/1.039)
        with self.assertRaises(ValueError):
            st.matched([{k:(5,6)}],[('G','X',10,.32)],7.)

    def test_frontier(self):
        prng=random.Random(107)
        for _ in range(10):
            test=[(prng.randrange(150,380),prng.randrange(30,90)) for _ in range(10)]
            t=p.frontier(test,6)
            for q in range(1,7):
                brute=[(sum(x for x,y in s),sum(y for x,y in s)) for s in combinations(test,q)]
                for w in range(150*q,380*q,31):
                    self.assertEqual(min((v for u,v in brute if u<=w),default=None),
                                     min((v for u,v in t[q] if u<=w),default=None))

    def test_mix_oracle(self):
        names=list(p.B['inputs'])
        data=[[t,'W',w,.01*(i+1)+3] for i,t in enumerate(names[:3]) for w in (.19,.25,.31)]
        books={name:[100,92,90.-i,83] for i,name in enumerate(p.B['outputs'])}
        curve=p.policies(data,books)
        for avg in (.201,.23,.26,.28,.31):
            brute=[]
            for comb in combinations(data,4):
                mix={g:sum(z[0]==n for z in comb) for n,(g,*_) in p.B['inputs'].items()}
                mix[p.G]=6
                widths=sum(p.app.item(p.B,r).norm/p.app.UNIT for r in comb)
                if not 2.15<=8*avg+widths<2.99-1.e-7:
                    continue
                payout=p.app.gross(p.B,mix,books)[2]
                cost=p.app.expense({'W':sum(x[3] for x in comb)})
                brute.append(payout*p.C.sell-cost)
            v,_=p.evaluate(curve,avg)
            if brute:self.assertAlmostEqual(v,max(brute))
            else:self.assertIsNone(v)

    def test_wait_and_fees(self):
        d=fixture()
        r=receipts()
        h=p.audit(d,r)
        self.assertFalse(h['eligible_for_review'])
        self.assertTrue(h['held']['ready'])
        self.assertAlmostEqual(h['held']['carried'],36*(1+.05*(21+1/24)/365))
        self.assertIsNotNone(h['conditional_net'][1])
        d['extra']=2.
        self.assertAlmostEqual(p.audit(d,r)['conditional_net'][1],h['conditional_net'][1]-2)
        r[0]['usable']='2026-12-27T12:00:00+08:00'
        self.assertNotIn('conditional_net',p.audit(d,r))

    def test_timing(self):
        d=fixture()
        r=receipts()
        r[0]['acquired']='2026-12-26T09:00:00+08:00'
        self.assertFalse(p.audit(d,r)['held']['ready'])
        for k,x in [('acquired','2026-12-27T12:00:00+08:00'),('acquired','2026-12-19'),
                    ('wear',r[1]['wear']),('name','other'),('paid_usd',math.inf)]:
            with self.assertRaises(ValueError):
                p.audit(d,[dict(r[0],**{k:x}),*r[1:]])

    def test_no_implicit_stock(self):
        d=fixture()
        self.assertNotIn('conditional_net',p.audit(d))
        d['rows']=d['rows']*2
        self.assertTrue(all(x['counts']==[0,3,1] for x in p.audit(d)['options']))
        for t,(g,*_) in p.B['outputs'].items():
            if g=='Glove':
                d['book'][t]=d['book'][t][:2]
        self.assertEqual(p.audit(d)['options'],[])
        with self.assertRaises(ValueError):
            p.audit(dict(d,kind='prefilter'))

    def test_cutoff(self):
        opts=[dict(returns=[50.,40.,None],support_cost=10.,end=.275)]
        self.assertEqual(p.evaluate(opts,.275),(None,None))
        self.assertEqual(p.evaluate(opts,.25,4),(None,None))
        self.assertAlmostEqual(p.evaluate(opts,.25,3,.05)[0],28.)
        with self.assertRaises(ValueError):
            p.evaluate(opts,.19)


if __name__=='__main__':
    unittest.main()
