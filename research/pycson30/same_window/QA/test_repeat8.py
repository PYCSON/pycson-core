"""B-only replay with a virtual clock and temporary original 316 writers."""
import contextlib
import io
import unittest
from pathlib import Path
import ready_writer
import repeat8
import ReviewReports


class Repeat(unittest.TestCase):
    def test_local(self):
        cases={'':'same_orders_twice','_nine':'same_orders_twice','_later':'same_orders_twice',
               '_lost':'support_short','_edge':'support_short','_timeout':'unverified','_lost_nine':'original_changed',
               '_gap':'stream_gap','_pending':'no_post_traffic',
               '_thin':None,'_rise':None}
        cases.update({case:'lost_orders' for case in
                      ('_new','_price','_fee','_qty','_shop','_buyer')})
        for name in ('legacy317','base327'):
            writer=Path(__file__).resolve().parents[2]/'observer'/'fixtures'/name/'journal316.py'
            for case,status in cases.items():
                with self.subTest(name=name,case=case),contextlib.redirect_stdout(io.StringIO()):
                    d,n,ops=ready_writer.run(writer,'source8_pair'+case)
                    self.assertEqual(d['paired_windows'],0)
                    self.assertNotIn('follow',d)
                    self.assertNotIn('original_ten_check',d)
                    self.assertNotEqual(ReviewReports.inspect(d)['status'],'paired_display')
                    if status is None:
                        self.assertEqual((n,ops),(4,['/arm','/first']))
                        self.assertNotIn('repeat8',d)
                        self.assertIn(d['support8']['status'],('below_five','support_short'))
                        continue
                    self.assertEqual((n,ops),(8,['/arm','/first','/finish']))
                    result=d['repeat8']
                    self.assertEqual(result['status'],status)
                    self.assertFalse(result['continuous_presence_proven'])
                    self.assertEqual((result['net_ev_usd'],result['verified_buyers'],
                                      result['added_samples'],result['execution_verified']),(None,0,0,False))
                    self.assertEqual(ReviewReports.interval(d)[1],d['exit_observation']['last_ms'])
                    self.assertNotIn('没有继续访问',repeat8.paired.present(d))
                    if status in ('support_short','original_changed'):
                        self.assertEqual(result['through_b2'],8 if case=='_lost_nine' else 7)
                        self.assertEqual(d['support8']['status'],'screen_only')
                    if status not in ('same_orders_twice','lost_orders'):
                        self.assertNotIn('same_top5',result)
                        continue
                    self.assertIn('原买单',repeat8.present(d))
                    self.assertEqual(result['span_ms'],17020)
                    self.assertEqual(result['common_gap_ms'],1476)
                    self.assertEqual(result['through_b2'],9 if case=='_nine' else 8)
                    self.assertEqual(result['same_top5'],[4,5,5,5] if status=='lost_orders' else [5]*4)
                    if case in ('_new','_buyer','_price','_qty'):
                        self.assertEqual(result['second_depth'],[5]*4)
                        self.assertEqual(result['same_accounts'],[4,5,5,5] if case=='_buyer' else [5]*4)
                    if case=='_fee':self.assertEqual(result['second_depth'],[4,5,5,5])

    def test_clock(self):
        # Ordered local reads do not suffice when the server times disagree.
        left=dict(stamps=[[1500,1600,1000]],stop=1600)
        right=dict(stamps=[[4000,4100,1000]],stop=4100)
        self.assertEqual(repeat8.compare(left,right,{}),{'status':'clock_conflict'})
