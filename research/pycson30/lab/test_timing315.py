"""Synthetic only. No market access, original order IDs or personal records."""
import itertools
import unittest
from dataclasses import replace
import timing315 as t


def sample():
    book={k:[59.,57.,55.,52.] for k in t.v.f.pulse.P['outputs']}
    mix=t.MIXES['3322']
    rows=[]
    for group,count in mix.items():
        for j in range(count):
            w=.242+j*.001
            title='StatTrak™ '+group+' (Field-Tested)'
            rows.append(t.i.Incoming(title,group,'proxy',1.02*(j+3),w,.00001,w,.00001,
                                     False,'LIS',t.LATE,3+j))
    return rows,book,mix


class TestTiming(unittest.TestCase):
    def setUp(self):
        self.z,self.book,self.mix=sample()
        self.a=[replace(x,day=t.EARLY) for x in self.z]
        self.fixed=[(self.mix,*t.bounds(self.mix,self.book))]

    def test_cross_day_conflicts(self):
        self.assertIsNone(t.solve(self.z[:-1]+self.a[:-1],self.mix,self.book))
        q,_=t.solve(self.z,self.mix,self.book,held=self.a[:2])
        self.assertEqual(q['early'],2)
        self.assertIsNone(t.solve(self.z,self.mix,self.book,held=self.a[:2],cap=1))
        self.assertAlmostEqual(q['net'][1],55*t.s.C.sell-t.s.C.fixed-q['cost'])

    def test_only_observed_asks(self):
        with self.assertRaises(ValueError):
            t.early_policy(self.z,self.mix,self.book)
        with self.assertRaises(ValueError):
            t.frontier([replace(self.z[0],marked=True)],[],self.fixed,0)
        with self.assertRaises(ValueError):
            t.solve(self.z,self.mix,self.book,cap=-1)
        with self.assertRaises(ValueError):
            t.solve(self.z,self.mix,self.book,discount_groups={t.D:1})

    def test_carry(self):
        q=t.replay(self.a,self.z,self.mix,self.book)
        self.assertAlmostEqual(q['immediate'],q['late']['cost'])
        for k,row in q['steps'].items():
            self.assertGreater(row['locked']['cost'],row['oracle']['cost'])
            self.assertEqual(row['locked']['early'],k)
            self.assertEqual(row['oracle']['early'],0)

    def test_reserves(self):
        sp=t.split(self.a,self.z,self.book)
        self.assertEqual(sp['precommit8']['early'],8)
        self.assertEqual(sp['any']['early'],0)
        self.assertEqual(sp['late']['face_breakout'],7.)
        self.assertLessEqual(sp['any']['net'][2],sp['any']['net20'][2])

    def test_frontier_against_enumeration(self):
        extra=[replace(x,raw=.302,wear=.302,face_usd=2.) for x in self.z[:1]+self.z[-1:]]
        q=t.frontier(self.z+extra,[],self.fixed,0)
        optimum=min(v[0]['cost'] for r in itertools.combinations(self.z+extra,10)
                    if (v:=t.solve(r,self.mix,self.book)))
        self.assertAlmostEqual(q['cost'],optimum)
        self.assertAlmostEqual(q['net'][1],q['bound'])
        self.assertFalse(q['hypothetical'])

    def test_floor_is_relaxed(self):
        options=[('missing',t.B,.17,.2,1.)]
        x=t.frontier(self.z,options,self.fixed,2)
        y=t.frontier(self.z,options,self.fixed,1)
        self.assertEqual(x['hypothetical'],{'missing':2})
        self.assertLess(x['cost'],y['cost'])
        self.assertAlmostEqual(x['cost']-x['base'],2*1.02*t.s.HOLD)
        self.assertIsNone(t.frontier(self.z[:-2],options,self.fixed,1))

    def test_whole_interval(self):
        z=self.z[:-2]
        q=t.frontier(z,[],self.fixed,0,anchor=(.31,.33))
        self.assertEqual(q['measured'][self.z[0].title],3)
        self.assertAlmostEqual(q['cost'],sum(map(t.pay,z)))
        risky=[replace(x,wear=.30) for x in z]
        self.assertIsNotNone(t.frontier(risky,[],self.fixed,0,anchor=(.50,.55)))
        self.assertIsNone(t.frontier(risky,[],self.fixed,0,anchor=(.50,.62)))
        with self.assertRaises(ValueError):
            t.frontier(self.z,[],self.fixed,0,anchor=(.50,.52))

    def test_missing_rank(self):
        title=t.s.groups(self.book)[t.G][2][0]
        self.book[title].pop()
        with self.assertRaises(ValueError):
            t.bounds(self.mix,self.book)

    def test_round_down(self):
        self.assertEqual(t.thresholds([15,12,11.25],2,1),[9.99,9.24])
        self.assertEqual(t.thresholds([10.11,12,11],2,1),[7.10,7.10])

    def test_friction(self):
        rows=[replace(x,face_usd=6.) for x in self.z]
        q=t.friction(rows,self.fixed)
        self.assertAlmostEqual(q[3]['gross']['net'][1],55-60)
        self.assertAlmostEqual(q[3]['six']['cost'],60*1.02*t.s.HOLD*.94)
        self.assertAlmostEqual(q[3]['break_even'],1-(55*t.s.C.sell-t.s.C.fixed)/(60*1.02*t.s.HOLD))
        self.assertGreater(q[4]['break_even'],q[3]['break_even'])

    def test_joint_no_double_discount(self):
        for rank in (3,4):
            rows=[replace(x,face_usd=5.) for x in self.z]
            q=t.joint(rows,self.book,.06,rank)
            self.assertAlmostEqual(q['cost'],(8*.94+2*.8)*5*1.02*t.s.HOLD)
            self.assertAlmostEqual(q['net'][1],55*t.s.C.sell-t.s.C.fixed-q['cost'])
