"""Offline end-of-window checks independent of the desktop distribution."""
import unittest
import test_focusmid
import focusclose


class Close(unittest.TestCase):
    def setUp(self):
        f=test_focusmid.Mid()
        f.setUp()
        self.f=f
        self.report=dict(ask_start_ms=0,bid_end_ms=30000,
                         wear_screen=dict(status='ten_screen',pressure_only=[1]),
                         pair4=f.apply(f.proof()))
        self.proof=f.proof()|dict(begin=11501,end=30000)

    def check_end(self,proof):
        focusclose.gate(self.report,proof,self.f.keys,self.f.lots[:8],self.f.lots[8:10])
        return self.report['pair4']

    def test_boundary(self):
        pair=self.check_end(self.proof)
        self.assertEqual(pair['closing']['bracketed_items'],10)
        self.assertEqual(pair['closing']['after_second_ms'],1)
        self.assertFalse(pair['closing']['continuous_presence_proven'])
        self.assertEqual(pair['pressure_only'],[0])

    def test_clock(self):
        for changes in (dict(begin=11500),dict(end=30001),dict(anchor=1),dict(end=11500)):
            self.setUp()
            pair=self.check_end(self.proof|changes)
            self.assertEqual(pair['status'],'close_clock_or_anchor')
            self.assertNotIn('pressure_only',pair)

    def test_no_closing(self):
        self.assertEqual(self.check_end(None)['status'],'close_no_budget_or_missing')
        self.assertNotIn('pressure_only',self.report['wear_screen'])

    def test_flow(self):
        self.report['pair4']['flow4']=dict(status='four_moving',pressure_only=[2])
        self.proof['states'][self.f.keys[9]]='absent'
        pair=self.check_end(self.proof)
        self.assertEqual(pair['flow4']['status'],'close_supplement_short')
        self.assertNotIn('pressure_only',pair['flow4'])

    def test_rebound(self):
        self.proof['states'].pop(self.f.keys[11])
        self.assertEqual(self.check_end(self.proof)['status'],'close_anchor_mismatch')

    def test_near(self):
        self.report['b_depth']=dict(second=[5]*4,unchanged_top5=[4]*4,missing_again=[0]*4)
        self.proof['states'][self.f.keys[2]]='price'
        self.assertEqual(self.check_end(self.proof)['status'],'close_base_short')
        self.assertFalse(self.report['b_depth'])
