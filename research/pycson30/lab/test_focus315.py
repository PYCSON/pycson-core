"""Synthetic data only. Keep fills, different buyer counts and quotes separate."""
from dataclasses import replace
import unittest

import focus315 as f

s=f.s
A,B,C=tuple(f.MIX)
T={g:next(n for n,(grp,*_) in f.pulse.P['inputs'].items() if grp==g) for g in f.MIX}


def example():
    rows=[[T[g],'W',.22+.003*j,5.] for g,k in f.MIX.items() for j in range(k)]
    return dict(format='check315',kind='double',code='pulse',reason='checked',extra=.25,
                started='2026-12-26T10:00:00+08:00',pass_seconds=[0,8,30,41],elapsed=58,
                rows=rows,first=rows,book={n:[59.,57.,55.,52.] for n in f.pulse.P['outputs']},
                known={n:[] for n in f.pulse.P['outputs']},market_calls=0)


def fixture():
    d=example()
    a=[s.Lot(n,f.pulse.P['inputs'][n][0],'proxy',p,
             raw/f.pulse.P['inputs'][n][-1],0.,raw)
       for n,site,raw,p in d['rows']]
    return a,d['book']


class TestFocus(unittest.TestCase):
    def test_pulse(self):
        d=example()
        z=f.pulse_case(d)
        self.assertEqual(z['state'],'double')
        self.assertEqual(z['known'],[None]*4)
        self.assertAlmostEqual(z['net'][2],55*s.C.sell-s.C.cost([50])-.25)
        self.assertAlmostEqual(z['net'][3],52*s.C.sell-s.C.cost([50])-.25)
        d['book'][next(iter(f.WEIGHTS))].pop()
        self.assertIsNone(f.pulse_case(d)['net'][3])

    def test_prefilter_not_an_exit(self):
        d=dict(example(),kind='prefilter',pass_seconds=[0,5],reason='far',known={},rows=[])
        self.assertEqual(f.pulse_case(d)['state'],'screen_only')
        d=example()
        d['book'][next(iter(f.WEIGHTS))]=[55.,53.]
        self.assertEqual(f.pulse_case(d)['state'],'depth_or_concentration')

    def test_budget_and_mirror(self):
        a,b=fixture()
        self.assertIsNone(f.supplement(a[:-1]+[a[-2]],[],b))
        z=f.supplement(a,[],b)
        self.assertAlmostEqual(z['net'][3],52*s.C.sell-s.C.fixed-50*s.HOLD)
        with self.assertRaises(ValueError):
            f.supplement(a,[a[-1]],b)

    def test_intervals_and_limits(self):
        a,b=fixture()
        band=(T[C],C,2.,.20,.35,2)
        self.assertIsNone(f.supplement(a[:-2],[],b,[band],2))
        self.assertIsNone(f.supplement(a[:-2],[],b,[band],1,True))
        z=f.supplement(a[:-2],[],b,[band],2,True)
        self.assertAlmostEqual(z['rest'],8*5*s.HOLD+4)
        self.assertEqual(z['relaxed'],{T[C]:2})
        self.assertIsNone(f.supplement(a[:-2],[],b,[(T[C],C,2.,.8,.9,2)],2,True))

    def test_floor_ceil(self):
        self.assertAlmostEqual(f.domestic_net(200,5),198*.99/5)
        self.assertAlmostEqual(f.domestic_net(200.01,5),197.01*.99/5)
        self.assertAlmostEqual(f.domestic_net(100.009,5),98*.99/5)
        self.assertAlmostEqual(f.domestic_net(200,5,sale_rate=.01),196*.99/5)
        with self.assertRaises(ValueError):
            f.domestic_net(200,0)

    def test_single_bid(self):
        _,b=fixture()
        self.assertAlmostEqual(sum(f.WEIGHTS.values()),1.)
        top={n:100. for n in f.WEIGHTS}
        self.assertAlmostEqual(f.blended(b,top,3),57*s.C.sell-s.C.fixed)
        self.assertAlmostEqual(f.blended(b,top,4),55*s.C.sell-s.C.fixed)
        self.assertIsNone(f.blended({},top,3))
        self.assertIsNone(f.weighted(f.leg_values({},4)))
        top.pop(next(iter(top)))
        with self.assertRaises(ValueError):
            f.exit_hypothesis(top,7.)

    def test_bad_grade(self):
        name=s.P90
        with self.assertRaises(ValueError):
            f.read_row(T[C],'0.150000',3.,{name:C},{name:(0.,.75)})
        val=f.read_row(T[C],'0.225000',3.,{name:C},{name:(0.,.75)})
        self.assertAlmostEqual(val.wear,.30)
        self.assertFalse(val.marked)
        self.assertIsNone(f.supplement([],[],fixture()[1]))
