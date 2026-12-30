"""Offline only. Change one timing, stock or demand fact on the real panel path."""
import contextlib
import io
from pathlib import Path
import unittest
import ready_writer
import paired
import ReviewReports


class TenWindow(unittest.TestCase):
    def test_original_writers(self):
        cases=dict(early=0,tie=1,mid=1,two=2,last=3,nine=1,requote=3,
                   late=None,price=1,replaced=1,fee=1,rise=None,lost=None,bounce=None)
        for name in ('legacy317','base327'):
            writer=Path(__file__).resolve().parents[2]/'observer'/'fixtures'/name/'journal316.py'
            for case,missing in cases.items():
                with self.subTest(writer=name,case=case),contextlib.redirect_stdout(io.StringIO()):
                    d,n,ops=ready_writer.run(writer,'source8_ten_'+case)
                    self.assertEqual((n,ops),(8,['/arm','/first','/finish']))
                    self.assertNotIn('follow',d)
                    self.assertNotEqual(ReviewReports.inspect(d)['status'],'paired_display')
                    if case=='late':
                        self.assertNotIn('ten_window',d)
                        self.assertEqual(d['stop_reason'],'material_drop')
                        self.assertEqual(d['repeat8']['added_samples'],0)
                        continue
                    q=d['ten_window']
                    self.assertEqual(q['added_samples'],0)
                    self.assertFalse(q['verified_buyers'] or q['execution_verified'] or q['continuous_presence_proven'])
                    self.assertIsNone(q['net_ev_usd'])
                    self.assertIn('原十件',paired.present(d))
                    if missing is None:
                        self.assertEqual(q['status'],'support_short' if case=='rise' else 'materials_lost')
                        self.assertNotIn('reads',q)
                        if case!='rise':self.assertEqual(q['not_invalidated'],9)
                        continue
                    a,b=q['reads']
                    self.assertEqual(q['base_count'],9 if case=='nine' else 8)
                    self.assertEqual(q['locked_mills'],29330 if case=='requote' else 29460)
                    self.assertEqual(a['depth'],[5]*4)
                    self.assertEqual(a['timed_depth'],[None]*missing+[5]*(4-missing))
                    self.assertEqual(a['pressure'] is None,missing>0)
                    self.assertEqual(q['two_full_reads'],not missing)
                    self.assertEqual(q['same_top5_timed'],not missing)
                    if case=='tie':self.assertEqual(a['request_after_quote_ms'][0],0)
                    if case=='mid':self.assertEqual(a['request_after_quote_ms'][0],-840)
                    if case=='fee':
                        self.assertEqual(q['status'],'below_five')
                        self.assertEqual(b['timed_depth'],[4,5,5,5])
                        self.assertIsNone(b['pressure'])
                        continue
                    self.assertEqual(q['status'],'second_only' if missing else 'two_reads')
                    self.assertEqual(b['timed_depth'],[5]*4)
                    self.assertEqual(q['same_top5'],{'replaced':[4,5,5,5],'price':[0]*4}.get(case,[5]*4))
                    p=b['pressure']
                    self.assertFalse(p['receipt_verified'])
                    if case=='price':
                        self.assertTrue(d['first_decision']['stage_or_better'])
                        self.assertFalse(p['pressure_stage'])
                        self.assertEqual(p['pressure_234_usd'][1],-12.991207)
                    elif case!='requote':
                        self.assertTrue(p['pressure_line_stress'])
                        self.assertEqual(p['pressure_234_usd'][1],4.039482)
                        self.assertEqual(p['pressure_stress_234_usd'][1],3.729299)
