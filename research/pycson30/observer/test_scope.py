import unittest,json
from unittest.mock import patch
from threading import Event
import test_wax as t,bridge_probe as p,scope_probe as q,scope_budget as budget

class Scope(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out={case:q.run(t,p,case) for case in q.CASES}
    def detail(self,name):
        r=self.out[name]
        self.assertIsNone(r['formal_lock'])
        self.assertEqual(r['state'],'depth_short')
        self.assertEqual(len(r['checks']),1)
        x=r['checks'][0]
        self.assertEqual(x['added_buyers'],0)
        self.assertTrue(x['diagnostic_only'])
        return x
    def test_shapes(self):
        for key in ('missing','blank','null','integer'):
            x=self.detail(key)
            self.assertEqual(x['transitions'][key+'->uuid'],1)
            self.assertEqual(x['uuid_per_read'],[4,5,5,4])
            self.assertEqual(x['status'],'singleton_fifth_observed')
            self.assertEqual(x['span_ms'],26900)
            self.assertEqual((x['mid']['original_ok'],x['tape_ok'],x['retained']),(10,10,8))
            self.assertEqual(self.out[key]['accounts'],[5,5,5,4])
            self.assertEqual(x['raw'][0]['eligible_by_'+key],1)
    def test_control(self):
        for key in ('alias','unchanged','extra_order'):
            x=self.detail(key)
            self.assertEqual(x['matched_single_uuid'],4)
            self.assertEqual(x['status'],'no_distinct_gain')
        self.assertEqual(self.detail('extra_order')['uuid_per_read'],[4,5,5,4])
    def test_terms_and_identity(self):
        for key in ('price','quantity','spent','terms','shape_flip','replaced'):
            self.assertEqual(self.detail(key)['status'],'no_comparable_defect')
        self.assertEqual(self.detail('owner_flip')['status'],'conflict_unknown')
    def test_times(self):
        for key,status in [('time_limit','repeat_outside_30s'),('bad_date','scope_overlap'),('cache','mid_overlap'),
                           ('no_clock','scope_clock_missing'),('missing_mid','material_not_verified')]:
            x=self.detail(key)
            self.assertEqual(x['status'],status)
            self.assertNotIn('matched_single_uuid',x)
    def test_selection(self):
        self.assertEqual(self.detail('first_title')['index'],0)
        # The legacy single-title diagnostic remains a control. New snapshot
        # arrivals now spend the same one-shot on a second four-title read.
        import waxarrival
        with patch.object(waxarrival,'preflight',return_value=False):
            old=q.run(t,p,'all_hidden')
        self.assertEqual(old['checks'][0]['matched_group_uuid'],0)
        self.assertEqual(old['checks'][0]['added_buyers'],0)
        self.assertTrue(old['checks'][0]['diagnostic_only'])
        empty=self.out['all_hidden']
        self.assertEqual(empty['calls'][1],['group','group2','own'])
        self.assertEqual(empty['checks'],[])
        self.assertEqual(empty['accounts'],[0]*4)
        self.assertEqual(empty['state'],'depth_short')
        self.assertIsNone(empty['formal_lock'])
        self.assertEqual(self.detail('duplicate_opaque')['status'],'singleton_gain_only')
        for key in ('own','wrong_wear','unknown_terms','four','strict','opaque','empty'):
            self.assertEqual(self.out[key]['checks'],[])
        self.assertEqual(self.out['strict']['state'],'D_observed')
        self.assertEqual(self.out['full']['state'],'D_bracket_only')
        self.assertTrue(self.out['full']['checks'][0]['passive'])
    def test_one_shot(self):
        original=t.feed324.Feed.call
        def call(feed,key,stage,params):
            page=original(feed,key,stage,params)
            names=params['name']
            if params.get('own'):return page
            if names==list(t.w.NAMES):page[-1]['by']=None
            if names==[t.w.NAMES[-1]]:page[:]=t.bids()[15:20]
            return page
        feed=t.follow325.Session().Feed('fixture',Event())
        with patch.object(t.feed324.Feed,'call',call):
            calls=[p.scan(t,feed,n%2,t.T+n*60000,'stable')[1].count('live') for n in range(8)]
        self.assertEqual(calls,[0,1,0,0,0,0,0,0])
    def test_pacing(self):
        self.assertEqual(budget.simulate(4,0)['waiting_ms'],40000)
        self.assertEqual(budget.simulate(3,0)['waiting_ms'],32000)
        self.assertTrue(budget.simulate(2,1000)['within_time_budget'])
        self.assertFalse(budget.simulate(2,1001)['within_time_budget'])
