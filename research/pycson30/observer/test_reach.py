import unittest,json
from fractions import Fraction as F
import test_wax as t,bridge_probe as p,by_probe as b,reach_probe,reach_oracle,waxreach

class Reach(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases={c:reach_probe.run(t,p,b,c) for c in reach_probe.NAMES}
    def record(self,c):
        return self.cases[c]['checks'][0]
    def supported(self,c):
        return self.record(c)['reach']['reused_only']
    def test_placement(self):
        a,b=map(self.record,('off_target','on_target'))
        self.assertEqual(a['reuse'],b['reuse'])
        self.assertEqual(a['products'],b['products'])
        self.assertEqual(a['reach']['all_labels'],b['reach']['all_labels'])
        self.assertEqual(self.supported('off_target')['status'],'no_covered_ten')
        self.assertEqual(self.supported('on_target')['status'],'upper_only')
    def test_price(self):
        r=self.supported('drop')
        self.assertEqual(r,self.supported('drop_first'))
        self.assertEqual(r,self.supported('crossed'))
        self.assertEqual(r['fee6']['stressed_fourth_negative_ceiling_usd'],-1.420161)
        self.assertEqual(r['fee2']['stressed_fourth_negative_ceiling_usd'],-.099496)
        self.assertTrue(r['fee2']['stress_excluded'])
        self.assertFalse(r['fee2']['strict_excluded'])
    def test_repetition(self):
        for case in ('spelling','disappear','exhausted','other_terms','other_band','self_lookalike'):
            self.assertEqual(self.supported(case)['status'],'no_covered_ten')
        self.assertEqual(self.supported('partial'),self.supported('on_target'))
        self.assertEqual(self.supported('duplicate'),self.supported('on_target'))
    def test_never_rescue(self):
        for case in ['no_stamp','no_material']:
            self.assertNotIn('reach',self.record(case))
        self.assertEqual(self.record('changed_owner')['reach']['status'],'invalid_unknown')
        self.assertEqual(self.cases['alias_merge']['checks'],[])
        self.assertEqual(self.cases['strict']['state'],'D_observed')
        for name,r in self.cases.items():
            if name!='strict':self.assertIsNone(r['strict_first'])
    def test_exhaustive(self):
        self.assertEqual(sum(reach_oracle.run()['verified_combinations'].values()),19591)
    def test_missing_prices_and_timeout(self):
        pool,a,b=reach_oracle.fixture()
        x=F(37,100)
        self.assertEqual(waxreach.audit(pool,a,b,x,0)['status'],'timeout_unknown')
        a[0].pop()
        self.assertEqual(waxreach.audit(pool,a,b,x)['status'],'price_not_recorded')
        for val in (0,-1,True,1000000000,'200'):
            a[0]=a[0][:8]+[val]
            self.assertEqual(waxreach.audit(pool,a,b,x)['status'],'invalid_unknown')
