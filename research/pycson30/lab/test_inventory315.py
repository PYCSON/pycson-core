"""Synthetic inventory / timing checks. No market calls."""
from dataclasses import replace
from itertools import combinations
from unittest import TestCase

import inventory315 as it

s=it.s


def fixture():
    b={n:[65.,58.,55.,51.] for n in s.rv.OUTPUTS}
    rows=[]
    for i in range(10):
        z=.24+i/500
        rows.append(s.Lot('Name (Field-Tested)' if i<8 else 'Other (Field-Tested)',
                        'Dreams & Nightmares' if i<8 else 'Snakebite','W',4.1+i*.1,z,0.,z))
    return rows,b


class TestTiming(TestCase):
    def test_carry_one(self):
        rows,b=fixture()
        old=[replace(x,face=1.2) for x in rows]+[rows[0]]
        pool=it.union([old,old,rows])
        self.assertEqual(len(pool),20)
        for k in [0,1,2,10]:
            z,p=s.solve(pool,b,prior_limit=k)
            self.assertEqual(k,z['earlier_slots'])
            self.assertEqual(10,len({x.raw for x in p}))
            self.assertAlmostEqual(s.C.cost([sum(x.face for x in rows[:10-k])+1.2*k]),z['cost'])

    def test_new(self):
        seq,b=fixture()
        p=it.first_seen([seq,seq[:-1],[seq[-1]],seq+[replace(seq[-1],raw=.30)]],seq[-1].title)
        self.assertEqual([2,0,0,1],[x['first_seen'] for x in p['W']])
        self.assertEqual(0,sum(x['first_seen'] for x in p['Market']))

    def test_partial_price(self):
        seq,b=fixture()
        seq[0]=replace(seq[0],venue='public')
        seq[1]=replace(seq[1],venue='Market')
        for n in (3,6,9):
            z,parts=s.solve(seq,b,discount=(n,.1),staged=True,load=.02,days=7)
            value=min(s.inspect([replace(x,face=.9*x.face) if x in marked else x for x in seq],b,
                                load=.02,days=7)['cost'] for marked in combinations(seq,n))
            self.assertAlmostEqual(value,z['cost'])
            self.assertEqual(n,sum(x.marked for x in parts))

    def test_no_stack(self):
        seq,b=fixture()
        for kw in [dict(prior_limit=-1),dict(prior_limit=11),dict(prior_limit=2,discount=(1,.25)),
                   dict(staged=True,discount=(10,.25)),dict(discount=(3,.15))]:
            with self.assertRaises(ValueError):
                s.solve(seq,b,**kw)
        with self.assertRaises(ValueError):
            it.union([[replace(seq[0],venue='public')],seq])

    def test_floor_and_wear(self):
        rows,b=fixture()
        data=[(x.title,x.group,.15,.38,dict(entries=[('one',4.,str(m)+' listed')],week=[3.7,4.1]))
               for x,m in [(rows[0],8),(rows[-1],2)]]
        self.assertIsNone(it.price_ceiling(data,b,'venues'))
        z=it.price_ceiling(data,b,'repeat',fee=.3)
        self.assertAlmostEqual(z['cost'],40*s.HOLD+.99+.3)
        self.assertAlmostEqual(z['net234'][1],55*s.C.sell-z['cost'])
        no={x.title:[.16]*10 for x in rows}
        self.assertIsNone(it.price_ceiling(data,b,'repeat',support=no))
        yes=it.observed(rows)
        self.assertAlmostEqual(it.price_ceiling(data,b,'repeat',support=yes)['cost'],z['cost']-.3)
        self.assertAlmostEqual(it.price_ceiling(data,b,'week')['cost'],37*s.HOLD+.99)

    def test_repricing_caps(self):
        rows,b=fixture()
        data=[(x.title,x.group,.15,.38,dict(week=[3.999,4.1])) for x in (rows[0],rows[-1])]
        out=it.ladder(rows,b,data)
        self.assertEqual(len(out),11)
        self.assertTrue(all(z['used']<=z['limit'] for z in out))
        self.assertTrue(all(z['net'][2]<=z['upper'][2] for z in out))
        self.assertTrue(all(a['upper'][2]<=b['upper'][2]+1e-8 for a,b in zip(out,out[1:])))
        self.assertGreaterEqual(out[10]['cost'],s.C.cost([39.99]))

    def test_duplicate_interval(self):
        rows,b=fixture()
        x=rows[0]
        alias=replace(x,raw=x.raw+1e-7,err=s.TOL)
        self.assertEqual(len(it.observed([x,x,alias])[x.title]),1)
