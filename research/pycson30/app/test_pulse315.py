"""Local fixtures, direct ten-subset checks and two-pass collection tests."""
from collections import Counter
from itertools import combinations
from unittest import TestCase
from unittest.mock import patch
import json
import random
import collect315 as c
import pulse315 as u
from test315 import Clock
from test_width315 import sample

e=u.e
F,D,S,G=list(u.P['inputs'])[:4]


def scene(n=6):
    rows=[[title,'W',.215+i*.002,4. if i==n-1 else 5.] for title in (D,S) for i in range(n)]
    return rows,{name:[65,61,57,54] for name in u.P['outputs']}


class Signals(TestCase):
    def test_pair_and_mirror(self):
        rows,b=scene()
        items=u.prices(rows+[rows[-1][:1]+['Market']+rows[-1][2:]])
        ref=u.references(items)
        z=u.search(items,ref,b,b)
        self.assertEqual((z['unique'],z['signals']),(12,2))
        for i,v in enumerate(z['tiers']):
            row=v['third']
            self.assertEqual(row['hits'],i)
            self.assertAlmostEqual(row['net'][2],57*e.SELL-e.expense({'W':50-i}))
            self.assertAlmostEqual(row['net'][3],54*e.SELL-e.expense({'W':50-i}))
        r=z['tiers'][2]['third']
        self.assertEqual(set(v[0] for v in r['rows'][:2]),{D,S})
        self.assertLess(r['caps']['fourth'],r['caps']['third'])
        self.assertGreater(r['caps']['fourth'],8.)
        self.assertEqual(z['gap'],0.)

    def test_disappearing(self):
        rows,b=scene()
        final=rows[:-1]
        final[5]=[D,'W',rows[5][2],5.1]
        stable=u.intersect(u.prices(rows),u.prices(final))
        self.assertEqual(len(stable),11)
        self.assertFalse(u.flags(stable,u.references(u.prices(rows))))
        thin={n:q[:3] for n,q in b.items()}
        z=u.search(stable,{},thin,{})['tiers'][2]
        self.assertIsNone(z['fourth'])
        self.assertIsNone(z['third']['known'][2])
        self.assertIsNone(z['third']['net'][3])
        self.assertFalse(u.search(stable,{}, {},{})['tiers'][2]['raw'])

    def test_validation(self):
        d=sample()
        self.assertTrue(u.verify(d)['legacy'])
        self.assertIn('不同买家',u.display(d,u.verify(d)))
        d['pass_seconds']=[0,8,10,22]
        with self.assertRaises(ValueError):u.verify(d)
        rows,b=scene()
        with self.assertRaises(e.Budget):u.search(u.prices(rows),{},b,{},limit=0)
        with self.assertRaises(ValueError):u.book_state(b,{n:[88] for n in b})
        with self.assertRaises(ValueError):u.prices([[D,'W',.62,5.]])

    def test_oracle(self):
        rng=random.Random(3052)
        for run in range(10):
            rows=[[n,rng.choice(['W','Market']),rng.uniform(.15,.375),round(rng.uniform(5,10),3)]
                  for n in (G,S,D,F) for j in range(3)]
            rows.append([D,'W',.213,5.51])
            rows.append([rows[0][0],'Market',rows[0][2],5.05])
            b={n:[98.,90.,rng.uniform(65,89),rng.uniform(40,62)] for n in u.P['outputs']}
            items=u.prices(rows)
            ref={q.key:11000 for q in items[:3]}
            z=u.search(items,ref,b,{})
            for cap in (0,1,2):
                answers=[]
                for seq in combinations(items,10):
                    if len({x.key for x in seq})!=10 or sum(x.key in ref for x in seq)>cap:continue
                    mix=Counter(map(u.group_of,seq))
                    mean=sum(x.norm for x in seq)/e.UNIT/10
                    if any(not (e.target.EDGES[k]+e.target.GUARD<=a+mean*(h-a)<e.target.EDGES[k+1]-e.target.GUARD)
                           for g,a,h,k in u.P['outputs'].values() if mix[g]):continue
                    net=[sum(mix[g]*b[n][i]/20*e.SELL for n,(g,*_) in u.P['outputs'].items())
                         -e.expense(u.paid_by(seq)) for i in range(4)]
                    answers.append([net[2],min(net[1]-1,net[2]),min(net[1]-1,net[3])])
                for j,key in enumerate(('raw','third','fourth')):
                    witness=z['tiers'][cap][key]
                    if not answers:self.assertIsNone(witness)
                    else:self.assertAlmostEqual(max(v[j] for v in answers),
                         witness[key] if j else witness['net'][2],places=7)


class PulseWire(TestCase):
    def get(self,rich):
        rows,b=scene()
        clock=Clock()
        refs={str(15201+i):n for i,(n,*_) in enumerate(rows)}
        units=[dict(item_id=i,name=n,price=round(x[3]*1000),float=x[2],delivery='instant')
               for (i,n),x in zip(refs.items(),rows)]
        orders=[dict(id=76100+10*i+j,name=n,price=round(b[n][min(j,3)]*1000),
                     game='csgo',filters=None,by='hidden'+str(j),filled=0,amount=1)
                for i,n in enumerate(b) for j in range(5)] if rich else []
        calls=[]
        def read(key,params,ids,lookup):
            if ids:
                calls.append(1)
                return units if len(calls)==1 else units[:-1]
            return orders[::5] if params.get('own') else orders
        with patch.object(c.w,'discover',return_value=refs),patch.object(c.wx,'request_once',read), \
             patch.object(c,'time',clock),patch.object(c.obs,'time',clock),patch.object(c.wx,'time',clock):
            return c.capture('pulse','example','',0.,lambda _:None,clock)

    def test_feed(self):
        d=self.get(True)
        for token in ['example','hidden','15201','item_id','https','76100']:
            self.assertNotIn(token,json.dumps(d))
        z=u.verify(d)
        self.assertEqual((d['wx_calls'],z['initial'],z['signals']),(6,2,1))
        self.assertAlmostEqual(z['tiers'][2]['third']['net'][2],54*e.SELL-e.expense({'W':49}))
        self.assertIn('重复 1 件',u.delta(d,dict(d,started='2026-12-26T20:00:00+08:00')))
        self.assertFalse(u.delta(d,d))
        d['rows'][0][-1]=.1
        with self.assertRaises(ValueError):u.verify(d)

    def test_no_depth(self):
        d=self.get(False)
        self.assertTrue(u.verify(d)['screen'])
        self.assertEqual(d['wx_calls'],3)
        self.assertIn('未确认',u.display(d,u.verify(d)))
