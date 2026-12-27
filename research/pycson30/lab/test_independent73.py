"""Offline-only synthetic observations. No asset IDs or outside services."""
from dataclasses import replace
from itertools import combinations
import unittest
import independent73 as f


def gate_data():
    g=f.gate
    rows=[[f.AUG,'W',.218+.0001*j,4.4] for j in range(8)]
    rows+=[[f.DJINN,'W',.6+.001*j,7.9] for j in range(4)]
    return dict(format='check315',code='gate',kind='double',version='3.15.3',extra=.4,
                started='2026-12-27T10:00:00+08:00',pass_seconds=[0,8,33,42],elapsed=44,
                book={n:[80.,78.,76.,74.] for n in g.OUT},known={n:[] for n in g.OUT},
                rows=rows,market_calls=0)


class Independent(unittest.TestCase):
    def setUp(self):
        self.gate=gate_data()
        self.book={k:[80.,78.,76.,74.] for k in f.s.rv.OUTPUTS}
        self.pool=[]
        for n,site,raw,p in self.gate['rows']:
            g,lo,hi=f.gate.INPUTS[n]
            self.pool.append(f.i.Incoming(n,g,'proxy',p*1.02,(raw-lo)/(hi-lo),0.,raw,0.,
                                           False,'LIS',f.t.LATE,p))

    def test_gate_without_new_inputs(self):
        data=f.replay_gate(self.gate)
        x=data['7C3H']
        self.assertEqual(x['state'],'matched')
        self.assertTrue(x['book']['gate4'])
        self.assertFalse(x['known']['gate3'])
        self.assertAlmostEqual(x['book']['net'][2],76*f.s.C.sell-f.gate.e.expense({'W':7*4.4+3*7.9},.4))
        self.assertEqual(data['7C2H1P']['state'],'unfilled')

    def test_no_imputed_orders(self):
        self.gate['book'][f.gate.WILDFIRE].pop()
        z=f.replay_gate(self.gate)['7C3H']['book']
        self.assertTrue(z['gate3'])
        self.assertFalse(z['gate4'])
        self.assertIsNone(z['net'][3])

    def test_no_cross_file(self):
        self.gate['code']='pulse'
        with self.assertRaises(ValueError):
            f.replay_gate(self.gate)

    def test_no_fake_stock(self):
        with self.assertRaises(ValueError):
            f.find([replace(self.pool[0],marked=True)]+self.pool,self.book)
        with self.assertRaises(ValueError):
            f.find([replace(self.pool[0],day=f.t.EARLY)]+self.pool,self.book)

    def test_nonstacking_fee(self):
        z,items=f.find(self.pool,self.book,2,base=.06,force=f.THREE)
        cost=((7*4.4+7.9)*.94+2*7.9*.8)*f.c.PRICE
        self.assertAlmostEqual(cost,z['bill'])
        self.assertEqual(z['special'],{f.DJINN:2})
        self.assertAlmostEqual(z['net'][2],76*f.s.C.sell-f.FIXED-cost)
        self.assertAlmostEqual(z['peak'],.35)

    def test_no_double_use(self):
        r=self.pool[:7]+self.pool[8:10]
        self.assertIsNone(f.find(r+[replace(r[0],source='Land')],self.book,2,force=f.THREE))

    def test_loss_top_up(self):
        z=f.resilience(self.pool,self.book)
        entries=z['missing']
        self.assertEqual(len(entries),10)
        for r in entries:
            new=r['replacement']
            self.assertAlmostEqual(new['third']-new['full_third'],
                                   (7.9 if r['title']==f.DJINN else 4.4)*.06*f.c.PRICE)
            self.assertEqual(new['retained_deals'],1 if r['deal'] else 2)

    def test_floor_count(self):
        with self.assertRaises(ValueError):
            f.one_per_price([(f.C,f.AUG,'a',4.),(f.C,f.AUG,'a',5.)])
        p=f.one_per_price([(f.C,f.AUG,'a',4.),(f.C,f.AUG,'b',4.2)])
        self.assertEqual(p[f.C],[4.,4.2])

    def test_guarded_nominal(self):
        z=f.economics(f.THREE,self.book)
        self.assertTrue(z['eligible'])
        self.book[f.gate.WILDFIRE]=[250.]*4
        self.assertFalse(f.economics(f.THREE,self.book)['eligible'])

    def test_margins_are_upper_bounds(self):
        p={g:[4.+n*.01 for n in range(10)] for g in f.INDEPENDENT}
        a=f.relaxed(p,self.book)
        self.assertEqual(a['counts']['compositions'],286)
        for k in range(3):
            self.assertGreaterEqual(a['best'][f'repeat_{k}_q3']['margin'],a['best'][f'one_{k}_q3']['margin'])

    def test_small_exhaustive(self):
        # Independent enumeration of legal stock subsets and both discounted labels.
        pool=[]
        for j,x in enumerate(self.pool):
            p=x.face_usd+.01*(j%5)
            pool.append(replace(x,face_usd=p,face=p*1.02))
        z,_=f.find(pool,self.book,2,base=.04,force=f.THREE)
        costs=[]
        for a in combinations(pool[:8],7):
            for b in combinations(pool[8:],3):
                ps=sorted(x.face_usd for x in a+b)
                costs.append((sum(ps[:8])*.96+sum(ps[8:])*.8)*f.c.PRICE)
        self.assertAlmostEqual(z['bill'],min(costs))

    def test_crossing(self):
        for n in self.book:
            self.book[n]=[70.,62.,55.,54.]
        x=f.cuts_only(self.pool,self.book,2,3)
        self.assertEqual(x['state'],'boundary')
        self.assertAlmostEqual(x['margin'],0.,places=6)
        self.assertGreater(f.find(self.pool,self.book,2,cut=x['rate']+.001)[0]['net'][2],0)
        self.assertLess(f.find(self.pool,self.book,2,cut=x['rate']-.001)[0]['net'][2],0)

    def test_aggressive_assumption(self):
        self.assertEqual(f.cuts_only(self.pool,self.book,2,4)['state'],'no_discount_needed')
        with self.assertRaises(ValueError):
            f.cuts_only(self.pool,self.book,0,3)

    def test_eight_without_repeated_floor(self):
        minima=[('AUG | Death by Puppy','FT','cash',4.25,7),
                ('FAMAS | Djinn','BS','cash',7.72,54)]
        z=f.absorption(self.pool,self.book,minima)
        self.assertAlmostEqual(z['by_replaced_aug'][0]['basis_face'],7*4.4+7.9)
        self.assertAlmostEqual(z['by_replaced_aug'][7]['basis_face'],7*4.25+7.9)
