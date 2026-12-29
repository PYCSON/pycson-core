"""No Internet. Full synthetic desktop sessions and a separate transport check."""
from threading import Event
from unittest.mock import patch
import unittest
import test_wax as t, bridge_probe as p, bracket_probe as b

class Bracket(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results={c:b.run(t,p,c) for c in b.CASES}

    def test_indistinguishable_on_all_primary_and_restricted_heads(self):
        for mode in ('outer','own','subset','mid','inner_repeat','repeat','offset'):
            def depth(case):
                all_rows=b.book(t,case,1,mode)
                return [len({r['by'] for r in all_rows if r['name']==n}) for n in t.w.NAMES]
            self.assertEqual(min(depth('one')),5)
            self.assertEqual(min(depth('alternating')),4)
            if mode in ('outer','repeat','subset','inner_repeat'):
                def visible(case):
                    return [r for r in b.book(t,case,1,mode) if mode in ('outer','repeat')
                            or r['name']==t.w.NAMES[3]][:100]
                self.assertEqual(visible('one'),visible('alternating'))
        self.assertEqual(self.results['one'],self.results['alternating'])
        self.assertIsNone(self.results['alternating']['mid_stress'])
        self.assertFalse(self.results['alternating']['bracket']['single_response'])

    def test_nested(self):
        for k,count in enumerate(('one','two','three'),1):
            a=self.results[count]
            self.assertEqual(a['state'],'D_bracket_only')
            self.assertTrue(a['bracket']['same_order_stress'])
            self.assertIsNone(a['mid_stress'])
            self.assertIsNone(a['stress'])
            self.assertEqual(a['ms'],[26900]*3)
            self.assertEqual(a['clock_B']['subset_indices'],list(range(4-k,4)))
            self.assertEqual(a['initial'][0][-k:],[4]*k)
            self.assertEqual(a['bracket']['six_read_depth'][1:],[5]*3)
            self.assertEqual(a['focus_calls'],['outer','own','subset','inner_repeat','repeat','offset'])
            z=a['clock_B']
            self.assertLess(z['subset_before'][1],z['mid_start'])
            self.assertLess(z['mid_end'],z['subset_after'][0]-1000)
            self.assertLess(z['subset_after'][1],z['outer_repeat_start']-1000)

    def test_no_aggregation(self):
        for case in ('self','short','anonymous','duplicate_owner','condition','short_both'):
            v=self.results[case]
            self.assertIsNone(v['fixed'])
            self.assertEqual(v['depth'][-1],4)
            if case!='condition':self.assertNotIn('inner_repeat',v['focus_calls'])
        self.assertEqual(self.results['conflict']['state'],'order_binding_conflict')
        self.assertIsNone(self.results['torn']['bracket']['stress'])
        self.assertEqual(self.results['torn']['accounts'][0][1],4)

    def test_fresh_after(self):
        for case in ('inner_replaced','drain','lost_again'):
            a=self.results[case]
            self.assertEqual(a['accounts'][-1][-1],4)
            self.assertEqual(a['state'],'same_order_depth_short')
        a=self.results['outer_replaced']
        self.assertEqual(a['accounts'][-1][1],4)
        self.assertEqual(a['state'],'repeat_limit_unknown')
        self.assertEqual(self.results['late_superset']['accounts'][1][0],5)
        self.assertEqual(self.results['late_superset']['bracket']['six_read_depth'][0],5)

    def test_no_rescue(self):
        v=self.results['price']
        self.assertEqual(v['stress234'][1][-1],-3.307709)
        self.assertTrue(v['bracket']['stage'])
        self.assertFalse(v['bracket']['stress'])
        self.assertEqual(self.results['silent_C']['state'],'mid_original_unverified')
        self.assertEqual(self.results['silent_C']['mid'][-1]['original_ok'],9)
        for c in ('price','expired','silent_C','cache','no_date','bad_date'):
            self.assertEqual(self.results[c]['fixed'],self.results['one']['fixed'])

    def test_time(self):
        for c,status in [('expired','repeat_outside_30s'),('cache','mid_overlap'),
                         ('no_date','subset_clock_unknown'),('bad_date','subset_date')]:
            self.assertEqual(self.results[c]['state'],status)
            self.assertIsNone(self.results[c]['bracket']['stress'])

    def test_no_promotion(self):
        a=self.results['single']
        self.assertIsNone(a['bracket'])
        self.assertTrue(a['mid_stress'])
        self.assertEqual(a['ms'],[17900]*3)
        self.assertEqual(a['focus_calls'],['outer','own','repeat'])
        a=self.results['mix']
        self.assertEqual(a['ms'],[17900,26900,17900])
        self.assertTrue(a['bracket']['stress'])
        self.assertIsNone(a['mid_stress'])

    def test_transport_only_named_zero_offsets(self):
        feed=t.follow325.Session().Feed('fixture',Event())
        name=next(iter(t.follow325.TARGET))
        feed.targets={'9001':dict(name=name)}
        log=[]
        def req(stage,params=None,ids=None):
            a=t.T+4000+4500*len(log)
            log.append(params)
            rows=[]
            if params and not params.get('own'):
                k=params['skip']
                rows=[r for r in b.book(t,'one',1,'outer') if r['name'] in params['name']][k:k+100]
            page=t.c.TimedPage(rows)
            page.stamp=[a,a+400,a//1000*1000]
            return page
        with patch.object(type(feed),'_request',side_effect=req):
            data=feed._bid_sample()
        self.assertIsNone(log[3])
        self.assertEqual(log[2],log[4])
        self.assertEqual(log[2],dict(name=[t.w.NAMES[3]],skip=0))
        self.assertEqual(log[0],log[5])
        self.assertEqual(log[6]['skip'],100)
        self.assertEqual(len(data['wax_window']['rows']),100)
        self.assertEqual(len(data['wax_window']['split']['before']['rows']),5)
