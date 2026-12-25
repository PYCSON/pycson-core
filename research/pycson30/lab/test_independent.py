from itertools import combinations,combinations_with_replacement
from collections import Counter
import unittest
import math
import random
import independent as i
import independent_top as top
import next_family as family
import route_depth
import arrivals

l=i.l
C=i.cs.CARD


def sample(groups='AB',n=10):
    items=[l.ro.Row(g,(g,x),1.+x*.02+(g!='A')*.37,.18+.01*x) for g in groups for x in range(n)]
    ex={g:[(g+k,0,1) for k in 'ab'] for g in groups}
    bids={g+k+' (Field-Tested)':[20.,19.,17.] for g in groups for k in 'ab'}
    return items,ex,bids


def pool(data):
    items,ex,bids=data
    return {g:[(r.price,math.inf,r.wear,g) for r in items if r.group==g] for g in ex},ex,bids


class Independent(unittest.TestCase):
    def test_default_and_pure(self):
        a,e,b=sample()
        self.assertEqual(l.solve(a,e,b)['mix'],{'A':6,'B':4})
        self.assertEqual(i.pick((a,e,b))['mix'],{'A':10})
        self.assertIsNone(l.solve(*sample('A')))
        self.assertIsNotNone(i.pick(sample('A')))
        self.assertIsNone(i.marginal(sample('A'),{})['old_cap'])

    def test_excluded_and_duplicates(self):
        a,e,b=sample(['Shattered Web','Prisma 2','Arabesque'])
        self.assertIsNone(i.pick((a,e,b)))
        with self.assertRaises(ValueError):
            i.pick((a+[a[0]],e,b))

    def test_risk_and_rebate(self):
        a,e,b=sample(n=6)
        for name in b:
            b[name]=[15.,14.,13.]
        z=i.best_cut([(a,e,b)],2,False)
        self.assertTrue(0<z['fraction']<1)
        self.assertAlmostEqual(z['ranks'][2],0,places=6)
        self.assertLess(i.pick((a,e,b),2,z['tested_below'])['score'],0.)
        self.assertIsNone(i.best_cut([sample('A',9)],2,True))

    def test_same_outputs(self):
        a,e,b=sample()
        v=route_depth.compare((a,e,b),{'A':4,'B':6},tuple(b))
        self.assertAlmostEqual(sum(v['loss'].values()),3*C.sell)
        self.assertEqual(v['posted']['mix'],{'A':4,'B':6})
        b[next(iter(b))].pop()
        self.assertEqual(route_depth.compare((a,e,b),{'A':4,'B':6},tuple(b))['status'],'incomplete_depth')

    def test_screens_against_enumeration(self):
        rng=random.Random(354)
        for q in [14,17,20,24]:
            a,e,b=sample('A',13)
            a=[l.ro.Row('A',r.key,rng.uniform(.9,2.4),rng.uniform(.15,.47)) for r in a]
            for t in b:
                b[t]=[q]
            rows=pool((a,e,b))
            priced=[]
            for pick in combinations(a,10):
                if sum(r.wear for r in pick)<3.795:
                    pr=sorted([r.price for r in pick],reverse=True)
                    priced.append([q*C.sell-C.cost([sum(pr)-d*sum(pr[:2])]) for d in (0,.2)])
            plain,cut=[max(p) for p in zip(*priced)]
            z=top.scan(*rows)
            self.assertGreaterEqual(z['upper']+1e-6,plain)
            if plain>-.5:
                self.assertAlmostEqual(plain,z['witness']['first_scenario'],places=6)
            nxt=family.screen(*rows)
            if cut>=1:
                self.assertAlmostEqual(cut,nxt['witness']['first'],places=6)
            else:
                self.assertIsNone(nxt['witness'])

    def test_rebates_never_duplicate(self):
        self.assertEqual(family.screen(*pool(sample('A',9)))['status'],'unpriced')
        self.assertEqual(family.screen(*pool(sample(['Gallery','Danger Zone'])))['status'],'unpriced')
        rows,e,b=pool(sample('A',10))
        rows['A'][-1]=(math.inf,5.,.23,'A')
        z=family.screen(rows,e,b)['witness']
        self.assertEqual(len(z['spend']),2)
        self.assertGreater(z['relaxed'],z['first'])
        self.assertEqual(sorted(p for _,p in z['discounted']),[1.16,5.])

    def test_flexible_arrivals(self):
        a,e,b=sample('AB',6)
        limits={g:(0.,1.) for g in e}
        for t in b:
            if t[0]=='B':
                b[t]=[25.,22.,20.]
        for count in (1,2):
            # Enumerate all held subsets and prospective collection tuples.
            values=[]
            for locked in combinations(a,10-count):
                for extra in combinations_with_replacement('AB',count):
                    mix=Counter(r.group for r in locked)+Counter(extra)
                    cost=sum(r.price for r in locked)+.8*sum(min(r.price for r in a if r.group==g) for g in extra)
                    values.append((17*mix['A']+20*mix['B'])*C.sell/10-C.cost([cost]))
            v=arrivals.fit((a,e,b),limits,count)
            self.assertAlmostEqual(max(values),v['score'],places=6)
            self.assertEqual(sum(v['held'].values())+len(v['proposed']),10)

    def test_arrival_box_and_depth(self):
        a,e,b=sample('A')
        # Nine high-wear inputs cannot reach a field-tested exit.
        high=[l.ro.Row('A',r.key,1,.55) for r in a]
        self.assertIsNone(arrivals.fit((high,e,b),{'A':(0.,1.)},1))
        self.assertIsNone(arrivals.fit((a,e,b),{'A':(0.,1.)},2,strict=True))
        self.assertIsNone(arrivals.fit((a,e,{t:q[:2] for t,q in b.items()}),{'A':(0.,1.)},2))
        entry=next(iter(arrivals.templates(a,{'A':(0.,.9)}).values()))
        self.assertAlmostEqual(entry[1],.15/.9)

class Pairs(unittest.TestCase):
    def test_pair_layers_against_full_enumeration(self):
        import spy_pairs as sp
        rng=random.Random(555)
        for _ in range(6):
            units=[(rng.randrange(40),rng.randrange(100)) for _ in range(14)]
            for count in (1,3,4):
                all_sets=[(sum(w for w,p in z),sum(p for w,p in z)) for z in combinations(units,count)]
                got=sp.frontier(units,count)
                for limit in (20,60,90,140):
                    self.assertEqual(min((p for w,p in got if w<limit),default=None),
                                     min((p for w,p in all_sets if w<limit),default=None))
        self.assertFalse(sp.frontier([(1,1)],2))

    def test_missing_orders_stay_unknown(self):
        from spy_replay import evaluate
        ledger={'W':30.,'Market':20.}
        w={'x':.6,'y':.4}
        self.assertEqual(evaluate(ledger,{'x':[61.,53.,50.],'y':[60.]},w)[1:],[None,None])
        with self.assertRaises(ValueError):
            evaluate(ledger,{'x':[61.,66.],'y':[60.]},w)
        z=evaluate(ledger,{'x':[62.,59.,50.],'y':[60.,58.,50.]},w)
        self.assertAlmostEqual(z[2],50*.98*.985*.99-.99-(50*1.039+.70)*(1+.05*14/365))
        self.assertTrue(z[0]>0>z[2])
