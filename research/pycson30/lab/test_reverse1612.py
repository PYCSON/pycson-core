"""Synthetic cases for the early rejection and exact 1612 repricing layers."""
from dataclasses import replace
from itertools import combinations
import unittest

import reverse1612 as r

t=r.t


def fixture():
    book={name:[59.,57.,55.,52.] for name in r.audit.p.P['outputs']}
    rows=[]
    for g,k in r.MIX.items():
        for j in range(k):
            raw=.24+j/1000
            price=10. if g==t.B else 5.
            rows.append(t.i.Incoming('StatTrak™ '+g+' (Field-Tested)',g,'proxy',
                        price*1.02,raw,.00001,raw,.00001,False,'LIS',t.LATE,price))
    return rows,book


class Inverse(unittest.TestCase):
    def setUp(self):
        self.rows,self.book=fixture()

    def test_higher_price_and_lock(self):
        n='StatTrak™ P90 | Shallow Grave'
        def row(w,p,z=False):
            return [n+' (Field-Tested)',w,p,'CSMoney','A$',z]
        def read(values):
            return r.read_panel(values,{n:t.G},{n:(0,.75)})
        a,b=read([row('0.2111',8.),row('0.2212',5.,True)])
        self.assertEqual(b,1)
        vis,clean,_=r.intersection(a,read([row('0.2111',10.),row('0.3210',8.)])[0])
        self.assertEqual(len(clean),1)
        self.assertAlmostEqual(vis[0].face_usd,10.*r.FX['A$'])
        with self.assertRaises(ValueError):
            read([row('0.2111',True)])

    def test_intervals_and_repeated_sightings(self):
        x=self.rows[0]
        q=replace(x,source='CSMoney',raw=x.raw+.000005)
        y=replace(q,raw=x.raw+.000035)
        panel={1:x,2:q,3:y}
        self.assertEqual(len(r.intersection(panel,panel)[1]),2)
        with self.assertRaises(ValueError):
            r.Base([*self.rows,q],self.book)

    def test_index_matches_cost_and_limits(self):
        x=r.reverse(self.rows,self.book)
        self.assertEqual(x['feasible'],1)
        self.assertAlmostEqual(x['minimum_buy'],60*r.RATE)
        caps=t.bounds(r.MIX,self.book)[2]
        self.assertAlmostEqual(x['two_cut'][0],(60-caps[1]/r.RATE)/20)
        self.assertAlmostEqual(x['one_cut'][1],(60-caps[2]/r.RATE)/10)
        self.assertAlmostEqual(x['eight_cut_given_pair20'][0],(56-caps[1]/r.RATE)/40)

    def test_exact_index_vs_forced_integer_program(self):
        pool=list(self.rows)
        for x in [self.rows[0],self.rows[1],self.rows[-3],self.rows[-1]]:
            for k in (1,2):
                w=.26+.055*k
                pool.append(replace(x,wear=w,raw=w,face_usd=x.face_usd-k*.8))
        index=r.Base(pool,self.book)
        pairs=[q for q in pool if q.group==t.B]
        rest=[q for q in pool if q.group!=t.B]
        for x,y in combinations(pairs,2):
            indexed=index.lookup(x.wear+y.wear,x.uncertainty+y.uncertainty)
            z=t.solve(rest,r.MIX,self.book,held=[x,y])
            self.assertEqual(indexed is None,z is None)
            if indexed:
                self.assertAlmostEqual(indexed[0]*r.RATE,z[0]['rest'])

    def test_dominated_higher_wear_is_needed(self):
        x=[replace(v,wear=.21) for v in self.rows]
        x.append(replace(x[0],raw=.31,wear=.31,face_usd=6.))
        idx=r.Base(x,self.book)
        self.assertAlmostEqual(idx.lookup(.42)[0],41)
        self.assertEqual(idx.fallbacks,1)

    def test_buffer_and_extra(self):
        b={k:[56.,55.,55.,55.] for k in self.book}
        idx=r.Base(self.rows,b,extra=1)
        self.assertAlmostEqual(idx.cap[0],(55*r.s.C.sell-.99-2.)/r.RATE)
        self.assertLess(40+idx.ceilings(.48)[0],idx.cap[0])
        self.assertIsNone(idx.lookup(1.9))
        with self.assertRaises(ValueError):
            idx.lookup(.5,-.1)

    def test_single_limits_reject_alias_and_retry_partner(self):
        pool=self.rows[:-1]
        index=r.Base(pool,self.book)
        self.assertIsNone(index.single_limits(.24001,.0001))
        self.assertEqual(index.single_limits(.26,.0001),
                         [round(v-10,2) for v in index.ceilings(.5,.00011)])
        with self.assertRaises(ValueError):
            index.single_limits(.20,-.01)
        alternate=replace(self.rows[-1],face_usd=13.)
        index=r.Base(pool+[alternate],self.book)
        self.assertEqual(index.single_limits(.24,.0001,.10),
                         [round(v-9,2) for v in index.ceilings(.481,.00011)])

    def test_single_cents_agree_with_full_solver(self):
        pool=self.rows+[replace(self.rows[1],raw=.17,wear=.17,face_usd=8.)]
        idx=r.Base(pool,self.book)
        item=replace(self.rows[-1],raw=.27,wear=.27,err=.00011,uncertainty=.00011,
                     face_usd=3.,face=3.*1.02)
        caps=idx.single_limits(.27,.00011)
        baseline=r.scenario(pool,self.book,forced=(item,))[0]
        for j,cap in enumerate(caps,1):
            value=baseline['net'][j]-(cap-3.)*r.RATE
            self.assertGreater(value,0)
            self.assertLessEqual(value,.01*r.RATE)

    def test_fees_and_expected_payoff(self):
        x,w=r.scenario(self.rows,self.book,pair=.2,base=.06,extra=.5)
        self.assertAlmostEqual(x['buy'],r.RATE*(16.+37.6))
        self.assertAlmostEqual(x['net'][1],55*r.s.C.sell-.99-.5-x['buy'])
        self.assertAlmostEqual(x['loss_probability3'],1.)
        with self.assertRaises(ValueError):
            r.scenario([replace(y,marked=True) for y in w],self.book)

    def test_optimistic_monotone(self):
        fake=r.c.Floor(t.G,'g','market',1.,8,0.,1.)
        curves=[r.optimistic(self.rows,[fake],self.book,j) for j in (0,1,2,3)]
        self.assertEqual([q['fantasy_slots'] for q in curves],[0,1,2,3])
        self.assertAlmostEqual(curves[0]['buy_lower'],60*r.RATE)
        self.assertAlmostEqual(curves[-1]['buy_lower'],48*r.RATE)

    def test_any_item_cut_vs_index(self):
        q=r.reverse(self.rows,self.book)
        for j in (3,4):
            for k,key in [(1,'one_cut'),(2,'two_cut')]:
                v=r.any_deal(self.rows,self.book,k,j)
                if k==1 and j==4:
                    self.assertGreater(q[key][j-3],1.)
                    self.assertEqual(v['state'],'insufficient')
                else:
                    self.assertEqual(v['state'],'boundary')
                    self.assertAlmostEqual(v['cut'],q[key][j-3])

    def test_no_silent_imputation(self):
        b={n:seq[:3] for n,seq in self.book.items()}
        with self.assertRaises(ValueError):
            r.Base(self.rows,b)
        self.assertIsNone(r.scenario(self.rows[:-1],self.book)[0])
        self.assertIn('state',r.reverse(self.rows[:-1],self.book))
