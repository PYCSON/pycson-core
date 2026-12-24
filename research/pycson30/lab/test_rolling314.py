"""Brute force reference on synthetic, small single-site markets."""
import unittest
import random
from itertools import combinations
from collections import Counter
from rolling314 import (Row,Frame,optimize,ledger,panel,ST_OUT,PREFIX,GRADES,regions,c,GUARD)


def enumerated(rows,prices,pin=None,gross=False):
    best = -float('inf')
    for ten in combinations(rows.values(),10):
        if pin and pin not in {r.key for r in ten}:
            continue
        counts = Counter(r.group for r in ten)
        if max(counts.values())>6:
            continue
        wear = sum(r.wear for r in ten)/10
        cost = sum(r.price for r in ten)
        net = -cost if gross else -cost*c.BUY-.99-c.SITE
        for g,k in counts.items():
            for skin,lo,hi in ST_OUT[g]:
                v = lo+(hi-lo)*wear
                edges = (.07,.15,.38,.45)
                if min(abs(v-x) for x in edges)<=GUARD:
                    net = -float('inf')
                    break
                grade = GRADES[sum(v>x for x in edges)]
                name = PREFIX+skin+' ('+grade+')'
                net += prices[name][2]*k/20*(1 if gross else c.SELL)
        best = max(net,best)
    return best


class TestRolling(unittest.TestCase):
    def test_reference(self):
        rng = random.Random(345)
        prices = {PREFIX+name+' ('+grade+')':[72,70,rng.uniform(29,69)]
                  for g in ('D','P') for name,*_ in ST_OUT[g] for grade in GRADES}
        for j in range(3):
            rows = {i:Row('D' if i<7 else 'P',i,rng.uniform(3,6),rng.uniform(.1,.72))
                    for i in range(14)}
            for pin,gross in [(None,False),(4,False),(None,True)]:
                p = optimize(rows,'st',prices,0,pin=pin,gross=gross)[0]['third']
                self.assertAlmostEqual(enumerated(rows,prices,pin,gross),p.net[2],places=6)
                if pin:
                    self.assertIn(pin,p.keys)

    def test_short_book_and_concentration(self):
        rows = {i:Row('Z' if i<6 else 'M',i,3,.30) for i in range(12)}
        prices = {s+j:[42,41,40] for s in 'MZ' for j in '01'}
        w = optimize(rows,'normal',prices,0)[0]
        self.assertTrue(w['gate'].ok)
        prices['Z0'] = [550,510,500]
        self.assertIsNone(optimize(rows,'normal',prices,0)[0]['gate'])
        prices['Z0'] = [50,49]
        self.assertIsNone(optimize(rows,'normal',prices,0)[0]['third'])
        self.assertNotIn('Z',regions('normal',prices))

    def test_reprice_or_absent(self):
        rows = {i:Row('Z' if i<6 else 'M',i,3,.30) for i in range(12)}
        book = {s+j:[42,41,40] for s in 'MZ' for j in '01'}
        f = Frame(10,20,rows,book,{}, {},{})
        plan = optimize(rows,'normal',book,0)[0]['third']
        missing = {k:v for k,v in rows.items() if k!=next(iter(plan.keys))}
        after = Frame(30,40,missing,book,{}, {},{})
        d = ledger(f,after,plan,0)
        self.assertIsNone(d['repriced'])
        self.assertEqual(d['same'],9)
        self.assertIsNone(d['old_thirds_seen'])
        self.assertAlmostEqual(d['old_cost_mark'],plan.net[2])

    def test_new_returns_and_cache(self):
        rows = {g+str(i):Row(g,g+str(i),3,.30) for g in 'MZ' for i in range(6)}
        book = {s+j:[42,41,40] for s in 'MZ' for j in '01'}
        changed = {**rows,'Z2':Row('Z','Z2',2.80,.30)}
        fs = [Frame(10,20,rows,book,{}, {},{}),
              Frame(30,40,{k:v for k,v in changed.items() if k!='Z0'},book,{}, {},{},frozenset({'Z2'})),
              Frame(50,60,changed,book,{}, {},{})]
        x,y,z = panel('normal',0,fs)['rounds']
        self.assertEqual((y['large_cuts'],z['returned'],z['first_seen']),(1,1,0))
        self.assertNotIn('without_recovery',x)
        self.assertAlmostEqual(y['without_recovery'],x['best']['net'][2])
        self.assertAlmostEqual(y['anchors'][0]['net'],y['best']['net'][2])
        self.assertAlmostEqual(y['without_cuts'],x['best']['net'][2])
