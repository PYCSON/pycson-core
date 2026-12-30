"""Synthetic desktop B-only route, real local HTTP and both historical writers."""
import contextlib
import io
from fractions import Fraction as F
from itertools import combinations
from pathlib import Path
import unittest

import ready_writer
import source8
import ReviewReports


class SourceTest(unittest.TestCase):
    def test_window(self):
        for name in ('legacy317','base327'):
            writer=Path(__file__).resolve().parents[2]/'observer'/'fixtures'/name/'journal316.py'
            for case,status in [
                ('','screen_only'),('_late','support_short'),('_rise','support_short'),
                ('_after','screen_only'),('_cut','screen_only'),('_gap','stream_gap'),
                ('_pending','no_post_traffic'),('_shop','below_five'),('_wear','below_five'),
                ('_fee','below_five'),('_qty','below_five')]:
                with self.subTest(name=name,case=case),contextlib.redirect_stdout(io.StringIO()):
                    d,n,ops=ready_writer.run(writer,'source8'+case)
                    self.assertEqual((n,ops),(4,['/arm','/first']))
                    self.assertEqual(d['paired_windows'],0)
                    self.assertEqual(ReviewReports.inspect(d)['status'],'first_only')
                    q=d['support8']
                    self.assertEqual(q['status'],status)
                    self.assertEqual((q['added_samples'],q['verified_buyers'],q['execution_verified'],
                                      q['net_ev_usd']),(0,0,False,None))
                    if case not in ('_fee','_qty'):
                        cov=d['exit_observation']['first']['first_coverage']
                        self.assertEqual(cov['closest_depth_only']['aligned'],[5]*4)
                    if status in ('stream_gap','no_post_traffic'):
                        self.assertNotIn('through_b1',q)
                        self.assertNotIn('depth',q)
                        continue
                    self.assertEqual(q['span_ms'],10040)
                    self.assertEqual(q['watermark_lag_ms'],4460)
                    self.assertEqual(q['initial_buckets'],8)
                    if status=='support_short':
                        self.assertEqual(q['through_b1'],7)
                        cause='price_rose' if case=='_rise' else 'withdrawn_or_relisted'
                        self.assertEqual(q['lost_listings'],{cause:1})
                        self.assertNotIn('depth',q)
                        if case=='_late':
                            self.assertEqual(d['first_decision']['materials']['distinct_buckets'],8)
                    else:
                        self.assertEqual(q['through_b1'],8)
                        self.assertEqual(q['depth'],[5]*4 if status=='screen_only' else [4,5,5,5])
                        self.assertEqual(sum(q['deficit']),int(status=='below_five'))
                        self.assertIn('初筛',source8.present(d))

    def test_relaxation(self):
        x=[F(i,11) for i in range(12)]
        self.assertIsNone(source8.envelope(x[:7]))
        lo,hi=source8.envelope(x)
        means=[(sum(v)+f)/10 for v in combinations(x,8) for f in (0,1,2)]
        self.assertEqual((lo,hi),(min(means),max(means)))
