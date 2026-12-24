"""Small synthetic pools. Prices are not market observations."""
from unittest import TestCase
from itertools import combinations
from collections import Counter
import procure314 as p
from rotation314 import discount
from bridge314 import c


class TestProcurement(TestCase):
    def setUp(self):
        self.bids={s+j:[42.,40.,39.8] for s in 'MZ' for j in '01'}
        self.rows=[(s,s+str(i),'W',3.4+i*.025,.32) for s in 'MZ' for i in range(6)]
        self.rows += [(s,k,'Market',q-.22,w) for s,k,_,q,w in self.rows[:5]]

    def test_compare_discount_with_enumeration(self):
        for cut in [0,.08]:
            rows=discount(self.rows,cut)
            def score(chosen):
                pay=Counter()
                for s,k,v,q,w in chosen:
                    pay[v]+=q
                cost=1.14+c.BUY*sum(pay.values())+c.SITE*len(pay)
                cost+=c.RESIDUAL*sum(max(0,5-1.03*v) for v in pay.values())
                return c.SELL*40-1-cost
            brute=max(score(ten) for ten in combinations(rows,10) if len({x[1] for x in ten})==10)
            self.assertAlmostEqual(brute,p.best(rows,self.bids,.15)[0]['margin'])

    def test_threshold(self):
        case=p.threshold(self.rows,self.bids,.15,{'Market'})
        self.assertGreater(case['bps'],0)
        self.assertLess(case['before']['margin'],0)
        self.assertGreater(case['after']['margin'],0)
        self.assertLess(case['after']['margin'],.01)

    def test_limit_and_currency(self):
        rows=[('M',str(i),v,float(i),.3) for v in ('W','Market') for i in range(100,0,-1)]
        out=p.limit(rows,{str(i):'MP9' for i in range(1,101)},{'MP9'})
        self.assertEqual(len(out),100)
        self.assertEqual(max(r[3] for r in out),50.)
        with self.assertRaises(ValueError):
            p.screens({'M':{'Market':[[23,.25]]}},7.)

    def test_grade_and_group(self):
        rows=[p.br.live_row(s,w,'W',4.,7.) for s,w in
              [('R',.32),('T',.17),('G',.402),('B',.415),('D',.27)]]
        self.assertEqual([x[0] for x in rows],['A','M','M','K','K'])
        self.assertAlmostEqual(rows[0][4],.5,places=7)
        with self.assertRaises(ValueError):
            p.economics(self.rows[:9]+[self.rows[0]],self.bids,0)
