"""Synthetic material bound checks. No transport."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import focusmid as m


class Mid(unittest.TestCase):
    def setUp(self):
        self.left=[dict(id=str(i),name='fixture',delivery='instant',wear=.22,
                        paint=12,seed=None,mills=4000) for i in range(1,13)]
        self.right=[dict(item_id=x['id'],name=x['name'],delivery='instant',float=.22,
                         paint_index=12,price=4000) for x in reversed(self.left)]
        self.keys=[int(x['id']).to_bytes(16,'big').hex() for x in self.left]
        self.lots=[NS(key=k) for k in self.keys]
        self.info=dict(status='original_twice',bounds=[5000,5100,11101,11500],pressure_only=[0])

    def proof(self):
        return m.capture(self.left,self.right,lambda _,k:int(k).to_bytes(16,'big'),0,9000,10100)

    def apply(self,proof,anchor=0):
        out=m.gate(self.info.copy(),proof,anchor,self.keys,self.lots[:8],self.lots[8:10])
        self.assertFalse(any(k in json.dumps(out) for k in self.keys))
        if out['status']!='original_twice':self.assertNotIn('pressure_only',out)
        return out

    def test_time(self):
        p=self.proof()
        self.assertEqual(self.apply(p)['midpoint']['second_cache_margin_ms'],1)
        for bad in [dict(begin=5100),dict(end=10101),dict(begin=10101),dict(anchor=1)]:
            self.assertEqual(self.apply(p|bad)['status'],'mid_clock_or_cache')

    def test_no_reassignment(self):
        p=self.proof()
        p['states'].pop(self.keys[-1])
        self.assertEqual(self.apply(p)['status'],'mid_anchor_mismatch')
        self.right[-1]['item_id']='99'
        self.assertEqual(self.apply(self.proof())['status'],'mid_base_short')
        self.assertEqual(self.apply(self.proof())['midpoint']['base']['held'],7)

    def test_eligibility(self):
        original=self.right[-1]
        for bad in [dict(name='changed'),dict(game='other'),dict(delivery='regular'),
                    dict(unlock_at='future'),dict(send_until='later'),dict(price=True),
                    dict(price=4001),dict(float=float('nan')),dict(float=.221),
                    dict(paint_index=None),dict(paint_index=13),dict(paint_seed=True)]:
            self.right[-1]=original|bad
            self.assertEqual(self.apply(self.proof())['status'],'mid_base_short',bad)

    def test_dropped_supplement(self):
        self.right.pop(2)
        out=self.apply(self.proof())
        self.assertEqual(out['status'],'mid_supplement_short')
        self.assertEqual(out['midpoint']['base']['held'],8)
        self.assertEqual(out['midpoint']['supplements']['held'],1)
