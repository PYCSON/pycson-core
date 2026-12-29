import unittest,json,random,re
import test_wax as t,bridge_probe as p,seat_probe as probe
from test_wax import s

class Seats(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r={case:probe.run(t,p,case) for case in probe.CASES}

    def test_no_retroactive_skip(self):
        for case in ('rotate','recovers','same_buyer_two','truncated'):
            d=self.r[case]
            self.assertTrue(d['mid_stress'])
            self.assertEqual(d['six'],[5,5,5,4])
            self.assertIsNone(d['cohort'])
            self.assertIsNone(d['observations'][-1]['stress234'])
            self.assertEqual(d['observations'][-1]['truncated'],case=='truncated')
            self.assertEqual(d['fixed'],self.r['steady']['fixed'])

    def test_same_owner_new_order_and_conditions(self):
        for case in ('same_owner','changed_condition','new_permission'):
            z=self.r[case]['observations'][-1]
            self.assertEqual(z['owners'],[5]*4)
            self.assertEqual(z['depth'],[5,5,5,4])
            self.assertFalse(z['fourth_product']['b_first']['order_retained'])
            self.assertTrue(z['fourth_product']['b_first']['account_retained'])

    def test_ties_use_response_order_not_hash(self):
        for case,kept in [('tie',False),('same_price_fifth',True)]:
            a=self.r[case]['observations'][-1]['fourth_product']
            self.assertEqual(a['b_first']['tie_accounts'],2)
            self.assertEqual(a['b_first']['ties_retained'],1)
            self.assertIs(a['b_first']['order_retained'],kept)
            self.assertEqual(a['stable_fifth_mills'],39000)
            self.assertTrue(self.r[case]['cohort'])

    def test_price_and_quantity(self):
        for case in ('owner_backup','reserve'):
            d=self.r[case]
            self.assertTrue(d['mid_stress'])
            self.assertEqual(d['six'],[5]*4)
            self.assertFalse(d['cohort'])
            self.assertEqual(d['observations'][-1]['stress234'][-1],-3.325858)
        for case,price,net in [('edge_below',28200,-.004501),('edge_above',28300,.022723)]:
            d=self.r[case]
            self.assertTrue(d['mid_stress'])
            self.assertIs(d['cohort'],net>=0)
            self.assertEqual(d['observations'][-1]['fourth_product']['stable_fifth_mills'],price)
            self.assertEqual(d['observations'][-1]['stress234'][-1],net)
        a=self.r['reduced']['observations']
        self.assertEqual([x['fourth_product']['b_first']['min_remaining'] for x in a],[3,2,1])
        self.assertIsNone(self.r['depleted']['observations'][-1]['fourth_product']['b_first']['min_remaining'])

    def test_current_prices_never_frozen(self):
        self.assertEqual([x['stress234'][-1] for x in self.r['drop_c']['observations']],
                         [2.935716,-3.325858,2.935716])
        self.assertFalse(self.r['drop_c']['cohort'])
        z=self.r['rank_move']['observations'][-1]['fourth_product']
        self.assertTrue(z['b_first']['order_retained'])
        self.assertEqual(z['stable_fifth_mills'],38500)
        self.assertTrue(self.r['only_at_second']['cohort'])

    def test_incomplete_and_local_only(self):
        for c in ('bad_mid','different_owner','lack'):
            self.assertIsNone(self.r[c]['six'])
            self.assertIsNone(self.r[c]['cohort'])
        self.assertNotRegex(json.dumps(self.r),r'[0-9a-f]{32}|abcdef12-')
        self.assertIsNone(t.trial()['six_read_depth'])

    def test_randomized_intersection_before_dedup(self):
        # Independent set oracle. Each book has five baseline accounts and
        # duplicate orders for some. Extra seats switch terms independently.
        rng=random.Random(12028)
        x=sum(s.BASE)/2
        for trial in range(80):
            seats=s.Seats()
            common=None
            for n in range(3):
                sides=[]
                for j in range(2):
                    side=[]
                    for i in range(4):
                        for k in range(13):
                            if k>=5 and rng.random()<.24:continue
                            side.append([i,'%032x'%(i*20+k+1),'%032x'%(1+k%9),
                                rng.randrange(300,501)*100,rng.randint(1,8),None,k>=5 and rng.random()<.2])
                    rng.shuffle(side)
                    sides.append(side)
                by=[{(i,k,u,allow):p for i,k,u,p,q,w,allow in side} for side in sides]
                both=by[0].keys() & by[1].keys()
                common=both if common is None else common & both
                got=seats.read(*sides,s.match(*sides),x,4,29600,False)
                for i in range(4):
                    buyers={k[2] for k in common if k[0]==i}
                    prices=sorted([max(min(b[k] for b in by) for k in common if k[0]==i and k[2]==u)
                                   for u in buyers],reverse=True)
                    self.assertEqual(got['accounts'][i],len(buyers))
                    self.assertEqual(got['by_product'][i]['stable_fifth_mills'],prices[4])
