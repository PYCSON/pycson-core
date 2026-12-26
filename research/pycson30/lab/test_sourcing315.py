"""Public examples are not used in these tests. Synthetic ladders only."""
from dataclasses import replace
from itertools import combinations
import random
import unittest
import sourcing315 as s


def setup():
    bids={n:[60.,57.,55.,51.] for n in s.rv.OUTPUTS}
    lots=[]
    for g,n,t in [('Glove',6,s.P90),('Dreams & Nightmares',4,'MP7')]:
        for i in range(n):
            m=.259+i/1000
            lots.append(s.Lot(t+' (Field-Tested)',g,'W',5.35+.01*i,m,0,m))
    return lots,bids


class TestSourcing(unittest.TestCase):
    def test_same_book(self):
        rows,b=setup()
        x,_=s.solve(rows,b)
        self.assertAlmostEqual(x['cost'],s.C.cost([sum(t.face for t in rows)]))
        self.assertAlmostEqual(x['net'][2],55*s.C.sell-x['cost'])
        self.assertIsNone(s.solve(rows,b,cap=5))
        self.assertIsNone(s.solve(rows,b,exclude=['Glove']))
        self.assertIsNone(s.solve(rows,b,forced={'Glove':4,'Dreams & Nightmares':6}))

    def test_merged_formats(self):
        rows,b=setup()
        alias=replace(rows[0],raw=rows[0].raw+1e-7,venue='public',err=s.TOL)
        self.assertIsNone(s.solve(rows[:-1]+[alias],b))
        sel=next(iter(s.matching(rows+[alias]).values()))
        self.assertEqual(sel['pairs'],1)
        sel=next(iter(s.matching(rows+[alias,alias]).values()))
        self.assertEqual(sel['pairs'],0)

    def test_ledger_rounding(self):
        rows,b=setup()
        source=[replace(r,venue='public') for r in rows]
        z,_=s.solve(source,b,load=.03,days=7,fixed=.29)
        self.assertAlmostEqual(z['cost'],.99+.29+sum(r.face for r in source)*1.03*(1+.05*21/365))
        self.assertIsNone(s.solve([replace(x,wear=.299,uncertainty=1.e-7) for x in rows],b))
        self.assertIsNone(s.solve([replace(x,wear=.215,uncertainty=1.e-7) for x in rows],b))

    def test_missing_depth(self):
        rows,b=setup()
        n=next(n for n in b if 'Buzz Kill' in n)
        b[n]=[70.,55.]
        self.assertIsNone(s.solve(rows,b))
        self.assertIsNone(s.solve(rows,b,events=2))

    def test_charge(self):
        rows,b=setup()
        mirror=replace(rows[0],venue='Market',face=5.10)
        picks=s.solve(rows+[mirror],b)[1]
        self.assertNotIn(mirror,picks)
        low=replace(mirror,face=1.)
        z,picks=s.solve(rows+[low],b)
        self.assertIn(low,picks)
        self.assertAlmostEqual(z['cost'],s.C.cost([sum(r.face for r in rows[1:]),1.]))

    def test_brute(self):
        rng=random.Random(318)
        for j in range(3):
            rows,b=setup()
            rows.extend(replace(rows[i],venue='public',wear=rng.uniform(.17,.34),
                                raw=.23+i/1000,face=rng.uniform(4.,6.)) for i in (0,1,6))
            all_z=[]
            for parts in combinations(rows,10):
                try:
                    all_z.append(s.inspect(parts,b,load=.012,days=7))
                except ValueError:
                    pass
            for gate in (True,False):
                objective=lambda z:z['guard'] if gate else z['net'][2]
                z,_=s.solve(rows,b,guard=gate,load=.012,days=7)
                self.assertAlmostEqual(objective(z),max(map(objective,all_z)))
                exact=min(max(0.,-objective(q)/(q['cost']-.99)) for q in all_z)
                h=s.threshold(rows,b,0,guard=gate,load=.012,days=7)
                self.assertAlmostEqual(h['fraction'],exact)

    def test_new_bid(self):
        rows,b=setup()
        x=s.solve(rows,b)[0]
        y=s.solve(rows,b,events=1)[0]
        z=s.solve(rows,b,events=2)[0]
        self.assertAlmostEqual(y['net'][2]-x['net'][2],.3*2*s.C.sell)
        self.assertAlmostEqual(z['net'][2]-y['net'][2],.3*2*s.C.sell)
        self.assertAlmostEqual(z['net'][3]-x['net'][3],.6*4*s.C.sell)
        self.assertAlmostEqual(x['net'][1],y['net'][1])
        self.assertEqual(len(z['hypothetical_bids']),2)
        self.assertTrue(all(len(v)==4 for v in b.values()))

    def test_peak(self):
        rows,b=setup()
        n=next(n for n in b if 'Buzz Kill' in n)
        b[n]=[200.,150.,60.,53.]
        x=s.solve(rows,b,events=1)[0]
        self.assertAlmostEqual(x['peak'],.45)
        self.assertLess(x['hypothetical_bids'][n],150.)
        self.assertGreater(x['hypothetical_bids'][n],60.)

    def test_remove(self):
        rows,b=setup()
        self.assertEqual(len(s.sequential(rows+rows,b,{'Glove':6,'Dreams & Nightmares':4})),1)

    def test_invalid(self):
        rows,b=setup()
        for kw in [dict(cap=-1),dict(factor=0),dict(events=3),dict(fixed=-1),
                   dict(days=-1),dict(forced={'Glove':1})]:
            with self.assertRaises(ValueError):
                s.solve(rows,b,**kw)

    def test_discount_under_wallet_minimum(self):
        rows,b=setup()
        rows[0]=replace(rows[0],venue='Market',face=5.01)
        rows[1]=replace(rows[1],venue='public',face=5.3)
        rows.append(replace(rows[-1],venue='W',face=5.5,raw=.32,wear=.32))
        for k in (1,2):
            trial,selected=s.solve(rows,b,load=.02,days=7,discount=(k,.31),guard=True)
            opt=-1e6
            for chosen in combinations(rows,10):
                for marked in combinations(chosen,k):
                    parts=[replace(x,face=x.face*.69) if x in marked else x for x in chosen]
                    opt=max(opt,s.inspect(parts,b,load=.02,days=7)['guard'])
            self.assertAlmostEqual(trial['guard'],opt)
            self.assertEqual(sum(r.marked for r in selected),k)

    def test_threshold_discount(self):
        rows,b=setup()
        orig=s.inspect(rows,b)
        for k in (1,2):
            for goal in (0.,-1.):
                margin=min(orig['net'][1]-1,orig['net'][2]-goal)
                exact=-margin/(sum(sorted(x.face for x in rows)[-k:])*s.C.buy)
                z=s.discount_gate(rows,b,k,goal=goal)
                self.assertAlmostEqual(z['threshold'],exact)
                self.assertAlmostEqual(z['undiscounted']['cost'],orig['cost'])
                q=z['at_gate']['net']
                self.assertAlmostEqual(min(q[1]-1,q[2]-goal),0.)

    def test_discount_alias(self):
        rows,b=setup()
        self.assertIsNone(s.solve(rows[:9],b,discount=(2,.2)))
        mirror=replace(rows[-2],venue='public')
        self.assertIsNone(s.solve(rows[:9]+[mirror],b,discount=(2,.2)))
        for d in ((-1,.2),(1,0.),(0,.1),(3,.1),(1,1.)):
            with self.assertRaises(ValueError):
                s.solve(rows,b,discount=d)

    def test_fixed_pair_budgets(self):
        rows,b=setup()
        for i in (6,7):
            rows[i]=replace(rows[i],venue='public',marked=True)
        v=s.pair_window(rows,b,{'MP7':(0.,1.)})
        self.assertLessEqual(v['minimum'],v['nominal_sum'])
        self.assertGreater(v['exclusive_maximum'],v['nominal_sum'])
        for name,load,days in [('base',0,0),('stress',.02,7)]:
            for k in ('max_face_both','max_face_fourth'):
                picks=[replace(x,face=v[name][k]/2) if x.marked else x for x in rows]
                z=s.inspect(picks,b,load,days)
                self.assertAlmostEqual(z['guard'] if k=='max_face_both' else z['net'][3],0.)
        self.assertIsNone(s.pair_window(rows[:-4],b,{}))
