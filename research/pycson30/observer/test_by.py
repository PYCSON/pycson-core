"""Acceptance checks for the isolated buyer-format diagnostic."""
import hashlib,json,unittest
from threading import Event
from unittest.mock import patch
import test_wax as t, bridge_probe as p, by_probe as b, waxby, waxwire

class ByChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results={case:b.run(t,p,case) for case in b.CASES}
    def sample(self,case):
        r=self.results[case]
        self.assertEqual(r['public_reads'],[1,2,1,1])
        self.assertIsNone(r['strict_first'])
        self.assertEqual(len(r['checks']),1)
        x=r['checks'][0]
        self.assertEqual(x['confirmed_additional_buyers'],0)
        self.assertIs(x['identity_confirmed'],False)
        return x
    def test_gate(self):
        for case in ['same_compact','echo','missing','null','blank','integer','placeholder','unknown_field',
                     'inactive','unsupported','wrong_band','own']:
            r=self.results[case]
            self.assertEqual(r['checks'],[],case)
            self.assertEqual(r['public_reads'],[1]*4,case)
    def test_shapes(self):
        for name in ('missing','null','blank','integer'):
            raw=self.results[name]['last_raw']
            self.assertEqual([raw[x+'by_'+name] for x in ('','eligible_')],[1,1])
        for name in ('inactive','own','unsupported','unknown_field'):
            raw=self.results[name]['last_raw']
            self.assertEqual(raw['format_opaque'],1)
            self.assertNotIn('eligible_format_opaque',raw)
    def test_four(self):
        for name in ('opaque','padded','compact','digits','price_only','partial_fill'):
            x=self.sample(name)
            self.assertEqual(x['status'],'format_review_only')
            self.assertEqual((x['retained'],x['mid']['original_ok'],x['tape_ok']),(8,10,10))
            self.assertLessEqual(x['span_ms'],30000)
            q=x['products'][-1]
            self.assertEqual((q['strict_first'],q['strict_repeated'],q['repeated_symbols'],q['min_remaining']),(4,4,5,1))
    def test_unidentifiable(self):
        self.assertEqual(self.sample('opaque'),self.sample('order_pseudonym'))
        self.assertEqual(self.results['all_opaque']['strict_depth'],[0]*4)
        self.assertEqual(self.sample('all_opaque')['reuse']['on_multiple_orders'],0)
    def test_reuse(self):
        x=self.sample('two_orders')
        q=x['products'][-1]
        self.assertEqual((q['cross_order_symbols'],q['repeated_symbols']),(1,5))
        self.assertEqual(x['reuse']['on_multiple_products'],0)
        self.assertEqual(self.sample('shared_products')['reuse']['on_multiple_products'],1)
    def test_same_order(self):
        for name in ('spelling','new_order','changed','quantity','terms','allow_change'):
            x=self.sample(name)
            self.assertEqual(x['status'],'symbol_short',name)
            self.assertEqual(x['products'][-1]['repeated_symbols'],4)
    def test_clocks_and_material(self):
        self.assertEqual(self.sample('second_clock')['status'],'repeat_clock_missing')
        for name in ('mid_missing','mid_rise'):
            self.assertEqual(self.sample(name)['status'],'material_not_verified')
            self.assertEqual(self.sample(name)['mid']['original_ok'],9)
    def test_strict_path(self):
        self.assertEqual(self.results['standard']['state'],'D_observed')
        self.assertEqual(self.results['standard']['checks'],[])
        self.assertEqual(self.results['strict_then_short']['state'],'fixed_wear_depth_short')
        self.assertIsNone(self.results['strict_after']['strict_first'])
    def test_private(self):
        seen=[]
        rows=t.bids()[:20]
        rows[-1].update(id=867654567,by='secret-6543456')
        v=waxwire.collect([],rows,set(),seen)
        pair=waxby.pack(seen,seen)
        v.update(format_pair=pair,basis='focus_head_pair',repeat=None)
        result=json.dumps(waxwire.seal(v,lambda kind,s:hashlib.sha256(s.encode()).digest()))
        for private in ('secret-6543456','867654567','abcdef12-'):
            self.assertNotIn(private,result)
        self.assertEqual(waxby.classify(dict(by='000000012',id=12),None),('order_echo',None))
    def test_budget(self):
        original=t.feed324.Feed.call
        def call(feed,key,stage,params):
            page=original(feed,key,stage,params)
            if params['name']==list(t.w.NAMES) and not params.get('own'):
                b.mutate(t,'opaque',0,False,page)
            return page
        feed=t.follow325.Session().Feed('fixture',Event())
        with patch.object(t.feed324.Feed,'call',call):
            runs=[p.scan(t,feed,n%2,t.T+60000*n,'stable')[1].count('live') for n in range(10)]
        self.assertEqual(runs,[0,1,0,1,0,1,0,0,0,0])
