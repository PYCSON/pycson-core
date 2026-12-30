"""Synthetic B-only pool. No network outside the temporary loopback server."""
import contextlib
import io
import random
import unittest
from fractions import Fraction as F
from itertools import combinations
from pathlib import Path
from types import SimpleNamespace
import ready_writer
import repeat8


class Pool(unittest.TestCase):
    def test_interval_against_enumeration(self):
        rng=random.Random(123)
        for _ in range(240):
            rows=[SimpleNamespace(key=i,bucket=(i,),cost=rng.randrange(8),wear=F(rng.randrange(21),20))
                  for i in range(rng.randrange(8,13))]
            lo=F(rng.randrange(100),100)
            hi=lo+F(1,100)
            def fits(group):
                total=sum(r.wear for r in group)
                return total<10*hi and total+2>=10*lo
            possible=any(fits(group) for group in combinations(rows,8))
            chosen=repeat8.pick_eight(rows,lo,hi)
            self.assertEqual(possible,bool(chosen))
            if chosen:
                self.assertEqual(len({r.key for r in chosen}),8)
                self.assertTrue(fits(chosen))
                self.assertEqual(chosen,repeat8.pick_eight(rows[::-1],lo,hi))

    def test_ambiguous(self):
        rows=[SimpleNamespace(bucket=(i//2,)) for i in range(16)]
        self.assertIsNone(repeat8.pin_support(None,dict(base=rows)))

    def test_pool(self):
        for name in ('legacy317','base327'):
            writer=Path(__file__).resolve().parents[2]/'observer'/'fixtures'/name/'journal316.py'
            for case in ('default','','_lost','_bounce','_buyer','_spare','_thin'):
                mode='source8_pool' if case=='default' else 'source8_pair_pool'+case
                with self.subTest(name=name,case=case),contextlib.redirect_stdout(io.StringIO()):
                    d,n,ops=ready_writer.run(writer,mode)
                    self.assertEqual(d['stop_reason'],'no_ten')
                    self.assertEqual(d['paired_windows'],0)
                    self.assertNotIn('follow',d)
                    self.assertNotIn('original_ten_check',d)
                    self.assertEqual(d['support8']['through_b1'],120)
                    self.assertEqual(d['support8']['depth'],[4,5,5,5] if case=='_thin' else [5]*4)
                    if case in ('default','_thin'):
                        self.assertEqual((n,ops),(4,['/arm','/first']))
                        self.assertNotIn('repeat8',d)
                        continue
                    self.assertEqual((n,ops),(8,['/arm','/first','/finish']))
                    r=d['repeat8']
                    self.assertEqual((r['unambiguous_at_pin'],r['pinned_count'],r['pinned_gallery'],
                                      r['pinned_mills']),(120,8,4,24028))
                    self.assertEqual((r['net_ev_usd'],r['verified_buyers'],r['added_samples'],
                                      r['execution_verified'],r['continuous_presence_proven']),
                                     (None,0,0,False,False))
                    if case in ('_lost','_bounce'):
                        self.assertEqual((r['through_b2'],r['status']),(7,'support_short'))
                        self.assertEqual(r['lost_listings'],
                            {'price_rose':1} if case=='_bounce' else {'withdrawn_or_relisted':1})
                        self.assertNotIn('same_top5',r)
                        continue
                    self.assertEqual((r['through_b2'],r['x_screen']),(8,r['pinned_x']))
                    self.assertEqual(r['second_depth'],[5]*4)
                    self.assertEqual(r['same_top5'],[4,5,5,5] if case=='_buyer' else [5]*4)
                    self.assertEqual(r['status'],'lost_orders' if case=='_buyer' else 'same_orders_twice')
