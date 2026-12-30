"""No market access. Synthetic panel, original writers, and a separate fee oracle."""
import json,unittest
from random import Random
from pathlib import Path
from fractions import Fraction as F
import standing_cases,ten

class Standing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture=json.loads(Path(__file__).with_name('standing_result.json').read_bytes())
        cls.cases=cls.fixture['current']['cases']

    def test_replay(self):
        actual=standing_cases.report()
        self.assertEqual(actual,self.fixture['current'])
        for k,row in actual['cases'].items():
            self.assertEqual(dict(row,standing=None),self.fixture['baseline']['cases'][k])
            self.assertEqual([row['pages'],row['CD'],row['locked_mills']],[16,2,29999])
            self.assertTrue(row['field_stage'])
            a=row['standing']
            self.assertTrue(a['through_D'])
            self.assertFalse(a['execution_verified'] or a['used_for_selection'] or a['additional_samples'])
            self.assertEqual(len(a['cuts']),4)

    def test_no_substitute(self):
        z={k:r['standing'] for k,r in self.cases.items()}
        for k in 'late gap swap fee zero repriced wear null leader'.split():
            with self.subTest(k=k):
                self.assertFalse(z[k]['stage_all'])
                self.assertIsNone(z[k]['cuts'][-1]['pressure'])
                self.assertEqual(z[k]['cuts'][-1]['with_reserve'],[3]*4)
        for k,start in dict(early=1,last=3,covered=2,badlater=2).items():
            self.assertEqual([c['lower_seats'] for c in z[k]['cuts']],[0]*start+[4]*(4-start))
            self.assertTrue(z[k]['stage_needs_lower'] and z[k]['stress_all'])
        self.assertEqual(z['badfirst']['reserve_orders'],0)
        self.assertTrue(z['badfirst']['stage_all'])
        self.assertFalse(z['badfirst']['stage_needs_lower'])
        self.assertEqual(sum(s['stage_all'] for s in z.values()),7)
        self.assertEqual(sum(s['stress_all'] for s in z.values()),6)

    def test_one_fen(self):
        up,down=[self.cases[k] for k in ('edgeUp','edgeDown')]
        self.assertEqual(dict(up,standing=None),dict(down,standing=None))
        for case,expected in ((up,-.999754),(down,-1.000193)):
            c=case['standing']
            self.assertEqual(c['stage_all'],expected>=-1)
            self.assertFalse(c['line_all'] or c['stress_all'])
            self.assertEqual(c['cuts'][-1]['pressure']['pressure_234_usd'][1],expected)

    def test_money(self):
        # Integer-fen fees and whole-yuan withdrawal reserve, independent of verify.payouts.
        rng=Random(710)
        for g in range(1,10):
            for _ in range(100):
                ladders=[sorted([rng.randrange(9000,42000) for i in range(4)],reverse=True) for j in range(4)]
                mills=rng.randrange(9000,63000)
                spend=(
                    F(1039*mills,10**6)+F(35,100))*(1+F(14,7300))
                def net(p):
                    after=p*985//1000
                    cash=after-100*((after+9999)//10000)
                    return (F(cash*99,66994)-1)*F(99,100)
                weights=[g,g,10-g,10-g]
                rev=[sum(net(b[k])*w/20 for b,w in zip(ladders,weights)) for k in (1,2,3)]
                ok=all(net(b[2])>=12 and w*net(b[1])/20<=F(45,100)*(
                    rev[1]+w*(net(b[1])-net(b[2]))/20) for b,w in zip(ladders,weights))
                actual,a,b=ten.after_removal(ladders,g,mills)
                self.assertEqual((a,b),(rev[1]-spend,rev[1]-spend*F(101,100)))
                self.assertEqual(actual['controls_ok'],ok)
                for factor,key in [(1,'pressure_line'),(F(101,100),'pressure_line_stress')]:
                    x,y,z=[r-spend*factor for r in rev]
                    self.assertEqual(actual[key],ok and x>=1 and y>0 and z>=0)
