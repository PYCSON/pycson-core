"""Compare exact DP and tilted screening with unpruned 14 choose 10."""
from itertools import combinations
import unittest
import repricing316 as z


class RepricingTest(unittest.TestCase):
    def test_reprice(self):
        p,e,d=z.p,z.e,z.d
        inputs=p.P['inputs']
        rows=[]
        for j,g in enumerate(d.ORDER):
            name=next(n for n in inputs if inputs[n][0]==g and n.endswith('(Field-Tested)'))
            for i in range([4,4,3,3][j]):
                rows.append(e.item(p.P,[name,'W',.356-.061*i,3+j+.101*i]))
        book={n:[55-j*.35-i*2 for i in range(5)] for j,n in enumerate(p.P['outputs'])}
        desk=d.Desk(rows,book,.27)
        routes={d.code(r[0]):r for r in desk.routes}
        for rate in [0,2000,5011]:
            sol=z.stress(desk,rate)
            best=[[-100.,-100.] for _ in range(3)]
            for ten in combinations(rows,10):
                mix={g:sum(p.group_of(x)==g for x in ten) for g in d.ORDER}
                route=routes.get(d.code(mix))
                if not route:continue
                lo,hi=route[4]
                if not lo<=sum(x.norm for x in ten)<hi:continue
                prices=sorted((x.price for x in ten),reverse=True)
                for j in range(3):
                    cost=d.bill(sum(prices)-sum(prices[:j])*rate/10000)
                    best[j][0]=max(best[j][0],route[2][1]-cost-desk.extra)
                    best[j][1]=max(best[j][1],route[3][1]-cost)
            for j in range(3):
                for n,v in zip(('q3','joint'),best[j]):
                    self.assertAlmostEqual(sol[str(j)][n]['objective'],v)
                    self.assertEqual(sol[str(j)][n]['gap'],0.)


if __name__=='__main__':
    unittest.main()
