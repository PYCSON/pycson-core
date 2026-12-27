import json
import random
import unittest
from datetime import date
from itertools import combinations
from unittest.mock import patch

import desk315 as q
import collect315 as io
from test315 import Clock

p,e=q.p,q.e
F,D,S,G=list(p.P['inputs'])[:4]


def sample():
    rows=[[name,'W',.201+i*.003,5.] for name in (D,S) for i in range(6)]
    book={n:[72,70,67,65,61] for n in p.P['outputs']}
    return dict(format='check315',code='pulse',kind='double',reason='checked',
                extra=.2,started='2026-12-26T13:00:00+08:00',pass_seconds=[0,5,31,42],
                elapsed=48,market_calls=0,rows=rows,first=rows,
                book=book,known={n:[] for n in book})


class DeskTests(unittest.TestCase):
    def test_joint_oracle(self):
        # Direct enumeration independently computes grade, spend and both gates.
        rng=random.Random(845)
        comparisons=0
        for j in range(14):
            b={n:[90,81,74,rng.uniform(52,69),rng.uniform(36,51)] for n in p.P['outputs']}
            rows=[[name,'W',rng.uniform(.15,.376),rng.randrange(3000,10500)/1000]
                  for name in (D,S,F,G) for i in range(3)]
            market=[[name,'Market',rng.uniform(.15,.376),rng.randrange(450,7600)/1000]
                    for name in (D,S,D,G)]
            base=p.prices(rows)
            other=p.prices(market)
            data=q.Desk(base,b,.3)
            z=data.batch(other)
            oracle=[[-float('inf')]*2 for i in range(3)]
            for ten in combinations(base+other,10):
                k=sum(x.site=='Market' for x in ten)
                if k>2:
                    continue
                ave=sum(x.norm for x in ten)/q.SCALE
                weights={}
                for n,(g,l,h,t) in p.P['outputs'].items():
                    count=sum(p.group_of(x)==g for x in ten)
                    if not count:
                        continue
                    val=l+ave*(h-l)
                    if not e.target.EDGES[t]+.0005<=val<e.target.EDGES[t+1]-.0005:
                        break
                    weights[n]=count/20
                else:
                    amounts=[sum(v*.99*(b[n][i]*e.SELL-.99) for n,v in weights.items())
                             for i in (2,3,4)]
                    cost=.3+e.expense(p.paid_by(ten))-.99
                    a=min(amounts[0]-1,amounts[1]-2*e.EPS)-cost
                    c=min(a,amounts[2]-cost)
                    oracle[k][0]=max(a,oracle[k][0])
                    oracle[k][1]=max(c,oracle[k][1])
                    if k:
                        v=tuple(x for x in ten if x.site=='Market')
                        bound=data.ceiling(tuple(sorted(p.group_of(x) for x in v)),sum(x.norm for x in v))
                        extra=q.bill(sum(x.price for x in v))
                        self.assertGreaterEqual(bound[0]-extra+1e-7,a)
                        self.assertGreaterEqual(bound[1]-extra+1e-7,c)
                    comparisons+=1
            for ref,res in zip(oracle,z['tiers']):
                for score,w in zip(ref,res):
                    if score==-float('inf'):
                        self.assertIsNone(w)
                    else:
                        self.assertAlmostEqual(score,w['margin'])
        self.assertGreater(comparisons,500)

    def test_missing_buyer_and_mandatory_fifth(self):
        d=sample()
        r=q.analyse(d)
        self.assertIsNone(r['buyers'])
        self.assertGreater(r['orders']['tiers'][0][1]['margin'],0)
        d['known']=d['book']
        self.assertIsNotNone(q.analyse(d)['buyers'])
        d['book']=d['known']={n:[70,67,65,61] for n in d['book']}
        self.assertIsNone(q.analyse(d)['orders']['tiers'][0][1])

    def test_real_holdings_not_mirrors(self):
        d=sample()
        held=[[D,.201,3.1,'2026-12-20']]
        r=q.analyse(d,held)['orders']
        self.assertEqual(r['base'],11)
        x=r['tiers'][0][1]
        self.assertEqual(x['items'][0][1],'Held')
        self.assertEqual(len({(n,w) for n,s,w,v in x['items']}),10)
        self.assertAlmostEqual(x['cost'],3.1*(1+.05*20/365)+q.bill(45000)+.2)
        with self.assertRaises(ValueError):
            q.analyse(d,held*2)
        for day in ('2026-12-27','2026-12-19'):
            with self.assertRaises(ValueError):
                q.analyse(d,[[D,.203,3.,day]])

    def test_all_held(self):
        d=sample()
        held=[[n,w,v,'2026-12-26'] for n,s,w,v in d['rows'][:10]]
        x=q.analyse(d,held)['orders']['tiers'][0][1]
        self.assertAlmostEqual(x['cost'],50*e.CARRY+.2)
        self.assertEqual({s for n,s,w,v in x['items']},{'Held'})

    def test_market_and_overlap(self):
        d=sample()
        d['rows']+=[[D,'Market',.201,1.],[D,'Market',.29,.6],[F,'Market',.25,.85]]
        d['market_calls']=2
        r=q.analyse(d)['orders']
        self.assertEqual((r['mirrors'],r['added']),(1,2))
        v=r['tiers'][2][1]
        self.assertAlmostEqual(v['outside'],q.bill(1450))
        self.assertAlmostEqual(v['cost'],q.bill(1450)+q.bill(40000)+.2)
        self.assertAlmostEqual(v['limit']-v['outside'],v['margin'])

    def test_double_and_guard(self):
        d=sample()
        for change in (dict(kind='prefilter'),dict(extra=float('nan')),
                       dict(pass_seconds=[0,5,6,9]),dict(first=[]),dict(known={})):
            with self.assertRaises((ValueError,AssertionError,RuntimeError)):
                q.checked(dict(d,**change))
        d['first']=[r[:3]+[r[3]+.2] for r in d['rows']]
        with self.assertRaises(ValueError):
            q.checked(d)
        with self.assertRaises(e.Budget):
            q.Desk(p.prices(sample()['rows']),d['book'],limit=1).batch([])

    def test_marginal_sale_risk(self):
        d=sample()
        d['book']={n:[102,100,99,87,13] for n in d['book']}
        a=q.analyse(d)['orders']['tiers'][0]
        self.assertGreater(a[0]['margin'],0)
        self.assertLess(a[1]['margin'],0)
        self.assertAlmostEqual(a[1]['risk4'],1)
        self.assertAlmostEqual(a[1]['net'][2],.99*(e.SELL*13-.99)-a[1]['cost'])

    def test_no_early_return_and_no_keys(self):
        d=sample()
        clock=Clock()
        refs={str(30000+i):x[0] for i,x in enumerate(d['rows'])}
        raw=[dict(item_id=j,name=r[0],price=5000,float=r[2],delivery='instant')
             for j,r in zip(refs,d['rows'])]
        def read(key,params,ids,lookup):
            return raw if ids else []
        def alt(key,profile):
            x=e.target.material(profile,D,.251,'Market',2.1)
            return clock.time(),clock.time(),{('ID1234',):x}
        with patch.object(io.w,'discover',return_value=refs),patch.object(io.wx,'request_once',read), \
             patch.object(io.w,'parallel_book',alt),patch.object(io,'time',clock), \
             patch.object(io.obs,'time',clock),patch.object(io.wx,'time',clock):
            z=io.capture('pulse','secret_test','second_test',0.,lambda _:None,clock,confirm_all=True)
        self.assertEqual(z['kind'],'double')
        self.assertEqual(z['market_calls'],2)
        self.assertEqual(q.analyse(z)['orders']['added'],1)
        for tok in ('secret_test','second_test','ID1234','item_id','30000','https'):
            self.assertNotIn(tok,json.dumps(z))
