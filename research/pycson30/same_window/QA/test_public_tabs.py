"""Synthetic display bounds. No remote access."""
from fractions import Fraction as F
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import public_tabs as p
import bands


def fixture():
    return dict(source='waxpeer_visible_tabs',urls=p.urls(),
        material_reads_ms=[[[t,t+100]]*2 for t in (0,8000,16000)],
        buy_tab_reads_ms_count=[[[t,t+200,12] for _ in range(4)] for t in (2000,10000)],
        distinct_listing_numbers=9,
        rows=[[int(i>=2),2000+i if i<2 else 4000+i,600,True,i if i<8 else -1,1,1]
              for i in range(9)])


class Display(unittest.TestCase):
    def test_counts_do_not_prove_identity(self):
        d=fixture()
        r=p.audit(d)
        self.assertTrue(r['display_timing']['strict_display_gaps'])
        self.assertTrue(r['display_timing']['both_buy_tab_starts_clear_1s'])
        self.assertEqual((r['verified_buyers'],r['independent_windows_added'],r['net_ev_usd']),
                         ([0]*4,0,None))
        d['buy_tab_reads_ms_count'][1][0][-1]=4
        self.assertEqual(p.audit(d)['conditional_headroom'],[-1,7,7,7])

    def test_boundary(self):
        d=fixture()
        d['buy_tab_reads_ms_count'][0][0][:2]=[1100,8000]
        d['material_reads_ms'][2][1]=[18000,30001]
        t=p.audit(d)['display_timing']
        self.assertFalse(t['strict_display_gaps'] or t['both_buy_tab_starts_clear_1s'] or t['within_30s'])
        d['buy_tab_reads_ms_count'][0][0][1]+=1
        with self.assertRaises(ValueError):p.audit(d)

    def test_no_substitution(self):
        d=fixture()
        d['rows'][2][5]=0
        d['rows'][3][6]=2
        self.assertEqual(p.audit(d)['both'],6)
        d['rows'][2][4],d['rows'][8][4]=-1,2
        with self.assertRaises(ValueError):p.audit(d)

    def test_alias_and_bad_data(self):
        for index,value in ((0,1),(1,2001),(2,True),(3,False),(4,-1),(5,-1)):
            d=fixture()
            d['rows'][0][index]=value
            with self.assertRaises(ValueError):p.audit(d)
        d=fixture()
        d['urls'].reverse()
        with self.assertRaises(ValueError):p.audit(d)

    def test_bounds_and_rounding(self):
        d=fixture()
        w=p.audit(d)['wear_if_pins_valid']
        total=(F(4001,4000)+F(sum(4000+i for i in range(2,8)),10000))
        x=(total-F(11,10000)+F(3,4))/10
        self.assertEqual(x,F(w['outer_mean'][0]))
        for trans,lo in zip(p.focuswear.TRANS,w['excluded_floor_6dp']):
            cap=F(lo)
            self.assertLessEqual(cap,trans[0]+trans[1]*x+p.GUARD)
            base=tuple(map(F,w['outer_mean']))
            self.assertIsNone(bands.intersection(['wear',[0,float(cap)]],trans,base))
            self.assertIsNotNone(bands.intersection(['wear',[0,float(cap+F(1,10**6))]],trans,base))

    def test_grade_edge(self):
        d=fixture()
        d['rows'][0][1]=1500
        d['rows'][2][1]=3800
        w=p.audit(d)['wear_if_pins_valid']
        self.assertEqual(F(w['display_normalized_sum'])+F(3,4)-10*F(w['outer_mean'][0]),F(15,20000))
