"""Independent assertions on full head data, repeats, budget and causal choices."""
import unittest
from copy import deepcopy
from fractions import Fraction as F
from unittest.mock import patch
from threading import Event
import test_wax as t, page_probe as p
from test_wax import s,w,c,T

class Paired(unittest.TestCase):
    def test_torn_never_five_simultaneous(self):
        for ix,expect in enumerate(([5,5,5,4],[4,5,5,5])):
            book=p.events(t,'torn',1,ix)
            self.assertEqual([len({r['by'] for r in book if r['name']==n}) for n in w.NAMES],expect)
        d=p.run(t,'torn')
        self.assertEqual(d['state'],'head_limit_unknown')
        self.assertIsNone(d['first'])
        self.assertEqual(d['best_counts'],[5,5,5,4])
    def test_exact_cap(self):
        d=p.run(t,'full')
        self.assertTrue(d['grade'])
        self.assertEqual(d['focus_ms'],[13400]*3)
        a,req=p.stimulus(t,'full',1,T)
        self.assertEqual(len(a['wax_window']['rows']),100)
        self.assertEqual(len(a['orders']),111)
        self.assertEqual([z[2] for z in req if w.NAMES[0] in z[1] and not z[0]],[0,0,100])
    def test_external_volume(self):
        v=p.run(t,'unrelated')
        self.assertTrue(v['grade'])
        self.assertEqual(v['request_counts'],[11]*4)
        self.assertEqual(v['full_ms'],[49400]*3)
        self.assertEqual(v['focus_ms'],[13400]*3)
    def test_same_owner_new_order(self):
        v=p.run(t,'new_B')
        self.assertEqual(v['state'],'same_order_depth_short')
        self.assertEqual(v['locked_count'],[10])
        self.assertEqual(v['second'],[[5]*4])
        self.assertEqual(v['same'],[[5,5,5,4]])
    def test_stable(self):
        base=p.run(t,'stable')
        for mode in ('raise_B','drop_B','drop_C','new_B'):
            self.assertEqual(p.run(t,mode)['first'],base['first'])
        self.assertEqual(p.run(t,'raise_B')['stressed'],base['stressed'])
        q=p.run(t,'drop_C')
        self.assertFalse(q['grade'])
        self.assertEqual([row[2] for row in q['stressed']],[2.935716,-3.325858,2.935716])
    def test_missing_evidence(self):
        for mode in ('spent_C','replace_C','lock_C','anonymous_C','change_C'):
            q=p.run(t,mode)
            self.assertIsNone(q['grade'])
            self.assertEqual(q['state'],'same_order_depth_short')
            self.assertEqual(q['locked_count'],[10]*2)
        self.assertEqual(p.run(t,'rebind_C')['state'],'order_binding_conflict')
    def test_no_replacement(self):
        q=p.run(t,'removed_between')
        self.assertEqual(q['locked_count'],[9])
        self.assertEqual(q['stressed'],[None])
    def test_same_user_fallback(self):
        q=p.run(t,'fallback')
        self.assertEqual(q['same'],[[5]*4]*3)
        self.assertEqual(q['stressed'][1][2],2.25511)
    def test_minimum_quantity(self):
        r=[0,'a'*32,'b'*32,49999,4,None,False]
        y=r[:];y[3:5]=[45000,2]
        self.assertEqual(s.match([r],[y]),[y])
        y[4]=0
        self.assertRaises(ValueError,s.match,[r],[y])
    def test_bad_clocks_close_after_first(self):
        for key in ('clock_B','cache_B'):
            v=p.run(t,key)
            self.assertTrue(v['first'])
            self.assertIsNone(v['grade'])
            self.assertEqual(v['locked_count'],[])
    def test_thirty_and_cache(self):
        d,_=p.stimulus(t,'stable',1,T)
        f=d['wax_window']
        stamp=s.timing(f['pages'],T,T+40000,T)
        for offset,stop,ok in [(9900,10300,False),(9901,10300,True),(29600,30000,True),(29600,30001,False)]:
            repeat=deepcopy(f['repeat'])
            repeat['pages'][0][1][:]=[T+offset,T+stop,T+offset//1000*1000]
            try:s.confirm_clock(stamp,repeat,T+40000);result=True
            except s.Skip:result=False
            self.assertEqual(result,ok)
    def test_metering(self):
        for key,count in [('under',5),('stable',6)]:
            d,calls=p.stimulus(t,key,1,T)
            self.assertEqual(len(calls),count)
            self.assertEqual(calls[0][1],list(w.NAMES))
            self.assertTrue(calls[1][0])
            self.assertEqual(set(sum((g for own,g,skip in calls if not own),[])),set(t.feed324.OUTPUTS))
            self.assertEqual(sum(len(g) for own,g,skip in calls if own),38)
            self.assertEqual(len(d['orders']),21)
    def test_duplicate_repeat_rejected(self):
        feed=t.follow325.Session().Feed('fixture',Event())
        first=c.TimedPage(t.bids());first.stamp=[T+4000,T+4200,T+4000]
        mine=c.TimedPage([]);mine.stamp=[T+8500,T+8800,T+8000]
        dup=c.TimedPage([first[0],first[0]]);dup.stamp=[T+13000,T+13200,T+13000]
        with patch.object(type(feed),'_request',side_effect=[first,mine,dup]):
            self.assertRaisesRegex(c.Problem,'ORDER_DUPLICATE',feed._bid_sample)
    def test_no_splice(self):
        pages=[(False,[T+4000,T+4100,T+4000],100),(False,[T+8200,T+8400,T+8000],25),
               (True,[T+12500,T+12600,T+12000],0)]
        self.assertRaisesRegex(s.Skip,'cross_page',s.timing,pages,T,T+30000,T)
