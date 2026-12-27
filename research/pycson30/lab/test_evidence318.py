"""Small-pool independent checks for the retrospective cases."""
import contextlib
import io
import unittest
from itertools import combinations

import test_conditional315 as original
import evidence318 as m
import calendar318 as cal
import fixed318


class TestEvidence(unittest.TestCase):
    def setUp(self):
        fx=original.TestSolver('test_free_mix_by_enumeration')
        fx.setUp()
        z=m.core
        names=[z.AUG,z.WW]
        s={n.split(' (')[0]:v for n,v in zip(names,[(0.,.4),(0.,1.)])}
        g=dict(zip(s,[z.CS,z.GA]))
        self.pool=(s,g,{},fx.rows,[fx.t],fx.sales)
        self.lines=[[z.AUG,'0.1600000',2.,'float'],[z.WW,'0.4130000',3.1,'float']]

    def test_unobserved_time_budget_and_duplicate(self):
        with contextlib.redirect_stdout(io.StringIO()):
            result=m.calculate(self.pool,[],[],self.lines)
        rows=self.pool[3]+m.e.old.v.intake(self.lines,self.pool[1],self.pool[0],{'float'})
        for tag,k,rate in [('ask_joint',0,1.),('joint2',2,1.),('discount96',2,.96)]:
            values=[]
            for ix in combinations(range(14),10):
                v=[rows[i] for i in ix]
                if sum(i>=12 for i in ix)>k or len({(x.title,x.raw)for x in v})!=10:
                    continue
                if not (sum(x.wear-x.uncertainty for x in v)>=3.7 and sum(x.wear+x.uncertainty for x in v)<4.14):
                    continue
                g=sum(x.group==m.core.GA for x in v)
                rev=[((10-g)*(83-2*j)+g*(82-2*j))*.99/20-.35 for j in (2,3,4)]
                cost=sum(rows[i].face_usd*(rate if i<12 else 1.) for i in ix)*m.f.r.RATE
                values.append(min(rev[0]-1,rev[1]-m.core.c.EPS,rev[2])-cost)
            self.assertAlmostEqual(max(values),result['scenarios'][tag]['margin'])

    def test_no_duplicate_dates_and_holding_fee(self):
        more=[self.lines[0][:3]+['CSFloat','2026-12-21']]
        with contextlib.redirect_stdout(io.StringIO()):
            result=cal.check(self.pool,[],[],self.lines,more)
        self.assertEqual(result['dates'],2)
        self.assertEqual(result['matched'],2)
        self.assertEqual(result['checks']['week2']['sub_count'],2)
        self.assertEqual(result['checks']['week2']['extra_hold_days'],7)
        self.assertAlmostEqual(result['checks']['week2']['cost'],
                               result['checks']['rolling2_26']['cost'])
        self.assertEqual(result['checks']['unlinked2']['sub_count'],0)

    def test_price_stress_threshold(self):
        r=fixed318.budget(16,50,[1.05,.9,-.1])
        self.assertLess(r['joint'],16)
        self.assertGreater(r['third'],16)
        self.assertAlmostEqual((r['stress']-16)*m.f.r.RATE*1.01,-.6)


if __name__=='__main__':
    unittest.main()
