"""No network, no production database, no credentials."""
import unittest, json, random
from fractions import Fraction as F
import waxcap as wc, waxscan as s, test_wax as t
import cap_probe as c, bracket_probe as b, bridge_probe as p, cap_oracle as o

class Ceiling(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d={case:c.run(t,p,b,case) for case in c.CASES}

    def test_later_price_not_backdated(self):
        a=self.d['jump']
        self.assertTrue(a['bracket']['stress'])
        self.assertIsNone(a['single'])
        self.assertEqual(a['pressure'][0][-1],2.935716)
        x=a['primary_caps'][0]
        self.assertEqual(x,self.d['low']['primary_caps'][0])
        self.assertEqual(x['price100_mills'],22000)
        self.assertTrue(x['fourth_excluded_both'])
        self.assertEqual(x['no_app']['stress_upper234'][-1],-1.692404)
        self.assertEqual(x['with_app']['stress_upper234'][-1],-.383323)
        self.assertEqual(x['no_app']['fourth_bound_inputs']['known_depth'],[86,5,5,4])
        self.assertFalse(x['proof_of_depth'])
        self.assertNotRegex(json.dumps(a),r'abcdef12-|[a-f0-9]{32}')

    def test_c_only_no_relock(self):
        a=self.d['C_only']
        self.assertEqual([r['mode'] for r in a['primary_caps']],['all_guarded_bands','fixed_ten','fixed_ten'])
        self.assertEqual([r['fourth_excluded_both'] for r in a['primary_caps']],[False,True,False])
        self.assertEqual(a['exclusion']['with_app']['first_failed_bid_seq'],6)
        self.assertEqual(a['fixed'],self.d['jump']['fixed'])

    def test_no_qualified_candidate(self):
        for k in ('unseen','unfunded'):
            self.assertIsNone(self.d[k]['fixed'])
            self.assertTrue(self.d[k]['last_rejected']['fourth_excluded_both'])
            self.assertIsNone(self.d[k]['exclusion'])

    def test_fee_and_boundary(self):
        self.assertEqual(set(self.d['fee_split']['exclusion']),{'no_app'})
        for col,l,h in [('with_app','edge23_3','edge23_4'),('no_app','edge28_2','edge28_3')]:
            self.assertTrue(self.d[l]['last_cap'][col]['fourth_stress_excluded'])
            self.assertFalse(self.d[h]['last_cap'][col]['fourth_stress_excluded'])
            self.assertIsNone(self.d[h]['single'])
        self.assertEqual(self.d['tie']['last_cap']['price100_mills'],28000)

    def test_uncertainty_not_sold_as_depth(self):
        for k in ('anonymous_high','conditional_high'):
            a=self.d[k]['primary_caps'][0]
            self.assertEqual(a['unresolved_peak_mills'][-1],39000)
            self.assertFalse(a['fourth_excluded_both'])
            self.assertEqual(a['no_app']['fourth_bound_inputs']['known_depth'][-1],4)
        self.assertTrue(self.d['duplicate_high']['last_cap']['fourth_excluded_both'])

    def test_bad_evidence_and_legacy(self):
        self.assertIsNone(self.d['short_page']['last_cap'])
        self.assertEqual(self.d['inverted']['last_cap']['status'],'invalid_or_incomplete')
        self.assertIsNone(self.d['inverted']['exclusion'])
        self.assertEqual(wc.audit((None,[],[]),None,None)['status'],'no_raw_price_evidence')
        for val in (False,1.1,-1,0,10**9):
            front=o.make_front(c.book(t,'low',1,'outer')[:100])
            front[0][-1][1]=val
            self.assertRaises(ValueError,wc.ceiling,front)

    def test_full_enumeration_and_interrupted_search(self):
        d=o.run()
        self.assertEqual(sum(d['valid_combinations'].values()),451868)
        self.assertEqual(d['checked_classes'],18)
        self.assertEqual(d['fallback']['mode'],'relaxed_all_bands')
        self.assertEqual(d['exact']['no_app']['stress_upper234'][2],-.726994)
        self.assertFalse(d['exact']['fourth_excluded_both'])

    def test_random_hidden_tails(self):
        # Full truth includes the orders deliberately anonymized, made
        # unsupported, or truncated in the replay. Upper ranks must dominate.
        rng=random.Random(1229)
        for _ in range(120):
            rows=[]
            for i in range(220):
                r=dict(game='csgo',name=rng.choice(t.w.NAMES),id=i+1,by=t.uid(rng.randint(1,18)),
                       price=100*rng.randint(180,450),amount=1,filled=0,
                       filters=None,allow_trade_locked=False)
                rows.append(r)
            rows.sort(key=lambda r:-r['price'])
            head=[r.copy() for r in rows[:100]]
            for r in head:
                u=rng.random()
                if u<.1:r['by']=None
                elif u<.18:r['filters']=dict(paint_seeds=[5])
                elif u<.21:del r['by']
            ready,upper,_=wc.ceiling(o.make_front(head))
            cap=upper(s.ladder(ready,F('.4')))
            for i,name in enumerate(t.w.NAMES):
                owners={}
                for r in rows:
                    if r['name']==name:owners.setdefault(r['by'],r['price'])
                for limit,truth in zip(cap[i],sorted(owners.values(),reverse=True)[2:5]):
                    self.assertGreaterEqual(limit,truth)

    def test_small_purchase_monotone(self):
        for cost in (100,4899,4999,5000,5001,6000):
            self.assertLess(s.purchase_cost(cost),s.purchase_cost(cost+1))
