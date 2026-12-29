"""Generated HTTP Date clocks, no market data or real accounts."""
import contextlib, io, json, random, subprocess, unittest
from functools import lru_cache
from math import inf
from pathlib import Path
from unittest.mock import patch
import test_ready as base
import calibration as c

@lru_cache(None)
def run(mode='nine',case='nine',shift=560,enabled=True):
    def readings(mode,first,length,extra):
        plan=[base.intervals(first,length),base.intervals(first+length+2400+shift,length+extra),
              base.intervals(3500,4580),base.intervals(3500,4580)]
        return json.loads(subprocess.check_output(['node',str(Path(__file__).with_name('supply_source.js')),
            'delta_life_event_'+mode,'',json.dumps(plan)]))
    z=base.h.f.Series()
    cls=c.Observed if enabled else c.firstbirth.Observed
    with contextlib.redirect_stdout(io.StringIO()),patch.object(base.ready,'Gated',cls),patch.object(base,'observations',readings):
        try:return base.scenario(z,case,'event_'+mode)
        finally:z.doCleanups()


def oracle(trials=2000):
    r=random.Random(6743)
    counts={'independent':0,'never':0,'finite':0}
    for _ in range(trials):
        a,b,d,e=-r.randrange(7),r.randrange(7),-r.randrange(7),r.randrange(7)
        stamps=[(r.randrange(5,16),25,r.randrange(2,11)) for j in range(2)]
        l=r.randrange(1,12)
        h=l+r.randrange(4)
        cut=r.randrange(6)
        failures=[abs(x-y) for x in range(a,b+1) for y in range(d,e+1)
                  if l<=cut+x or h>max(stamps[0][2],stamps[0][0]+x)
                  or h>max(stamps[1][2],stamps[1][0]+y)]
        truth=min(failures,default=inf)-1
        got=c.allowance((l,h),cut,stamps,[(a,b),(d,e)])
        if got!=truth:raise AssertionError((got,truth))
        counts['independent' if got==inf else 'never' if got<0 else 'finite']+=1
    return counts


class Calibration(unittest.TestCase):
    def test_exhaustive(self):
        self.assertTrue(all(oracle().values()))
        with self.assertRaises(ValueError):c.allowance((2,3),0,[],[(0,1),(2,4)])
        with self.assertRaises(ValueError):c.allowance((3,2),0,[],[(0,1),(1,4)])

    def test_groups(self):
        r=random.Random(815)
        for _ in range(400):
            pages=[[(r.randrange(7),r.randrange(-1,8),123,False) for i in range(13)] for j in range(4)]
            expected=max((e for e in range(8) if all(len({k for k,h,_,_ in p if h>=e})>=5
                                                       for p in pages)),default=-1)
            self.assertEqual(c.budget(pages),expected)

    def test_price_follows_intact_row(self):
        rows=[[(k,inf,12000-k*100,False) for k in range(5)]+[(2,0,11999,True)] for _ in range(4)]
        high=c.score(rows,0,4,30000)
        low=c.score(rows,1,4,30000)
        self.assertEqual(low['depth'],[5]*4)
        self.assertEqual(low['explicit_depth'],[0]*4)
        self.assertGreater(high['conditional_only']['pressure_234_usd'][0],
                           low['conditional_only']['pressure_234_usd'][0])

    def test_edge(self):
        d=run()['second_birth']
        self.assertEqual(d['last_full_depth_ms'],96)
        self.assertEqual(d['at_limit']['depth'],[5,6,6,6])
        self.assertEqual(d['one_ms_beyond']['depth'],[4,6,6,6])
        self.assertIsNone(d['one_ms_beyond']['conditional_only'])
        self.assertEqual(d['independent_offsets']['seats'],15)
        self.assertEqual(d['constant_offset']['explicit_depth'],[0]*4)
        self.assertEqual(d['recovered_seats'],5)
        for field in ['execution_verified','added_samples','verified_buyers','used_for_selection',
                      'material_reselected','expiry_inferred']:self.assertFalse(d[field])
        self.assertIsNone(d['real_ev_usd'])
        self.assertIsNone(d['observed_drift_ms'])

    def test_cadence(self):
        d=run(shift=0)['second_birth']
        self.assertEqual(d['recovered_seats'],0)
        self.assertEqual(d['depth_basis'],'insufficient')
        self.assertNotIn('last_full_depth_ms',d)

    def test_no_future(self):
        self.assertEqual(run('good','sparse')['second_birth']['independent_offsets']['seats'],20)
        self.assertEqual(run('nine','pair')['second_birth'],run('nine','dLost')['second_birth'])
        self.assertEqual(run('nine','withdrawSecond')['second_birth']['status'],'not_bracketed')

    def test_linkage(self):
        for name in ['b2id','b2fee','b2terms','b2price','b2frozen']:
            with self.subTest(name=name):
                d=run(name,'sparse')['second_birth']
                self.assertEqual(d['constant_offset']['depth'],[4,6,6,6])
                self.assertEqual(d['depth_basis'],'insufficient')
        self.assertEqual(run('sameShop','sparse')['second_birth']['constant_offset']['depth'],[4]*4)
        self.assertEqual(run('mixed','sparse')['second_birth']['constant_offset']['explicit_depth'],[3]*4)

    def test_observation_only(self):
        for name,case in [('nine','nine'),('good','sparse'),('b2fee','sparse')]:
            current=dict(run(name,case))
            current.pop('second_birth')
            self.assertEqual(current,run(name,case,560,False))


if __name__=='__main__':
    print(json.dumps(dict(synthetic=True,market_windows=0,oracle=oracle(),
        unshifted=run(shift=0)['second_birth'],second_sweep_delayed_by_560_ms=run()['second_birth'],
        changed_fee=run('b2fee','sparse')['second_birth'],independent=run('good','sparse')['second_birth']),
        indent=2,sort_keys=True,allow_nan=False))
