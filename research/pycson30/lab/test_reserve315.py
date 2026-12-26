"""Independent small-pool checks for two-stage procurement."""
import unittest
import random
from itertools import combinations
from dataclasses import replace
import reserve315 as a
s=a.s


def fixture():
    b={n:[67.,61.,56.,53.] for n in s.rv.OUTPUTS}
    items=[]
    for i in range(12):
        g='Glove' if i<3 or 8<=i<=9 else 'Dreams & Nightmares'
        x=.223+i*.004
        place=['W','Market','LIS','Land'][i%4]
        row=s.Lot(g+' (FT)',g,place if place in a.W else 'public',3.5+.08*i,x,0.,x)
        items.append(a.Ask(row,place))
    return items,b


class Reserve(unittest.TestCase):
    def test_exhaustive(self):
        for seed in range(3):
            items,b=fixture()
            rng=random.Random(seed)
            for i,t in enumerate(items):
                o=t.row
                x=rng.uniform(.20,.352)
                items[i]=a.Ask(replace(o,wear=x,raw=x,face=rng.uniform(3.1,6.5)),t.site)
            inc=.06
            best=-float('inf')
            w=[x for x in items if x.site in a.W]
            p=[x for x in items if x.site in a.PUB]
            for r in combinations(w,2):
                for t in combinations(p,2):
                    init=[x for x in items if x not in r+t]
                    try:
                        q=a.ledger([init,list(r),list(t)],b,flat=.18)
                    except ValueError:
                        continue
                    best=max(best,q['net3']+inc*q['early_bill'])
            z=a.solve(items,b,flat=.18,discount=inc)
            self.assertAlmostEqual(z['adjusted3'],best,places=6)

    def test_distinct(self):
        rows,b=fixture()
        o=rows[0].row
        rows[-1]=a.Ask(replace(o,venue='public',err=s.TOL,raw=o.raw+1.e-7),'LIS')
        self.assertIsNone(a.solve(rows,b))
        with self.assertRaises(ValueError):
            a.ledger([rows[:8],rows[8:10],rows[10:]],b)

    def test_instant(self):
        rows,b=fixture()
        z=a.solve(rows,b,n=0,tails=(a.ALL,))
        q=s.solve([o.row for o in rows],b,load=.02)[0]
        self.assertAlmostEqual(z['net3'],q['net'][2],places=6)
        self.assertAlmostEqual(z['plans'][0]['cost'],q['cost'])

    def test_ledger(self):
        rows,b=fixture()
        x=rows[0]
        self.assertAlmostEqual(a.bill([x],0.,.02,.25),s.C.cost([x.row.face])-s.C.fixed)
        w=rows[2:4]
        self.assertAlmostEqual(a.bill(w,7.,.02,.35),
                  (sum(x.row.face for x in w)*1.02+.70)*(1+.05*21/365))
        p=a.solve(rows,b,discount=.06,guard=True)
        for trial in p['plans']:
            self.assertAlmostEqual(trial['late_cap'][0]-trial['late_bill'],
                min(trial['net'][1]-1,trial['net'][2])+p['early_bill']*.06)

    def test_depth_and_wear(self):
        rows,b=fixture()
        self.assertIsNone(a.solve(rows,b,inset=.039))
        for title in b:
            if 'Buzz Kill' in title:b[title]=b[title][:2]
        self.assertIsNone(a.solve(rows,b))

    def test_near(self):
        rows,_=fixture()
        x=rows[2]
        y=a.Ask(replace(x.row,err=s.TOL,raw=x.row.raw+1.e-7,face=2.),'Land')
        h=a.overlap([x,y])['common']
        self.assertEqual(h['near'],1)
        self.assertEqual(h['lower'],1)
        self.assertEqual(a.overlap([x,x,y])['common']['single'],0)

    def test_invalid(self):
        rows,b=fixture()
        for kw in [dict(n=11),dict(discount=-.01),dict(fee=-1),dict(tails=((),)),
                   dict(forced={'Glove':3})]:
            with self.assertRaises(ValueError):
                a.solve(rows,b,**kw)
        with self.assertRaises(ValueError):
            a.Ask(rows[0].row,'Land')

    def test_fractional_gate(self):
        rows,b=fixture()
        for key in b:b[key]=[60.,53.,42.,40.]
        z=a.pair_gate(rows,b,seed=.12,discount=.03)
        self.assertGreater(z['late_cut'],0.)
        self.assertAlmostEqual(z['objective'],0.,places=6)
        self.assertLess(a.solve(rows,b,discount=.03,late_cut=z['late_cut']-.001,guard=True)['objective'],0)
        self.assertAlmostEqual(a.early_gate(rows,b,-1.)['adjusted3'],-1.,places=6)
