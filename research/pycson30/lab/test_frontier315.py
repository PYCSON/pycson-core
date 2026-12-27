from datetime import date
from itertools import combinations
import unittest

import frontier315 as f

a = f.a


def day(d):
    return date(2026,12,d)


class TestFrontier(unittest.TestCase):
    def setUp(self):
        self.bands = {a.CS:(.301,.535,('a','b')),a.SP:(.334,.542,('c','d'))}
        self.d = {n:[(price-j,'ECO') for j in range(6)]
                  for n,price in zip('abcd',[65.,55.,85.,70.])}
        self.q = f.risk_budget(a.PAIR,self.bands,a.gate(a.PAIR,self.bands,self.d),self.d)
        self.opts = [(a.PAIR,self.bands,self.q)]
        keys = [s.split(' (')[0] for s in (a.AUG,a.WW)]
        self.schema = dict(zip(keys,[(0.,.4),(0.,.56)]))
        self.groups = dict(zip(keys,[a.CS,a.SP]))
        rows = [[a.AUG,format(.16+i*.001,'.7f'),6.+i*.1,'LIS'] for i in range(9)]
        rows.extend([[a.WW,'0.3810000',11.,'LIS'],[a.WW,'0.4210000',10.,'LIS']])
        self.asks = f.e.old.v.intake(rows,self.groups,self.schema,{'LIS'})
        self.raw = [[a.WW,'0.3850000',5.,'CSFloat','2026-12-12'],
                    [a.WW,'0.4280000',4.,'CSFloat','2026-12-19'],
                    [a.WW,'0.4030000',6.,'CSFloat','2026-12-18'],
                    [a.AUG,'0.1600000',3.5,'CSFloat','2026-12-12']]
        self.sales = f.parse_sales(self.raw,self.groups,self.schema,27)

    def test_venue_depth_never_spliced(self):
        eco = {'a':[(20.,'ECO')]*5,'b':[(18.,'ECO')]*4}
        wax = {'a':[(50.,'W')]*4+[(17.,'W')],'b':[(10.,'W')]*5}
        z = f.select_book(eco,wax)
        self.assertEqual(z,dict(a=eco['a'],b=wax['b']))

    def test_dates(self):
        self.assertEqual(len(f.parse_sales(self.raw*2,self.groups,self.schema,27)),4)
        self.assertFalse(f.parse_sales(self.raw,self.groups,self.schema,7))
        for pos, bad in [(0,'CZ'),(3,'LIS'),(4,'2026-12-28')]:
            row = list(self.raw[0])
            row[pos]=bad
            with self.assertRaises((ValueError,KeyError)):
                f.parse_sales([row],self.groups,self.schema,27)

    def test_span_endpoints(self):
        p=f.Replay(self.asks,self.sales[:3])
        z=p.search(self.opts,2)['cap4']
        self.assertEqual(z['separation_days'],1)
        self.assertAlmostEqual(z['cost'],(50.8+10.)*f.r.RATE)
        p=f.Replay(self.asks,self.sales[:3],7)
        self.assertAlmostEqual(p.search(self.opts,2)['cap4']['cost'],(50.8+9.)*f.r.RATE)
        self.assertEqual(f.Replay(self.asks,[self.sales[0],self.sales[2]]).search(
            self.opts,2)['cap4']['separation_days'],6)

    def test_against_enumeration(self):
        p=f.Replay(self.asks,self.sales)
        for k in (0,1,2,3,10):
            for share in (1.,.94):
                p.reprice(share)
                trial=[]
                for items in combinations(p.seq,10):
                    dates=[p.days[id(x)] for x in items if id(x) in p.days]
                    if len(dates)>k or (dates and (max(dates)-min(dates)).days>6):
                        continue
                    if sum(x.group==a.CS for x in items)!=8:
                        continue
                    if len({(x.title,x.raw)for x in items})!=10:
                        continue
                    trial.append(sum(x.face_usd*(1 if x.source=='CSFloat' else share)
                                     for x in items)*f.r.RATE)
                z=p.search(self.opts,k)['cap4']
                self.assertAlmostEqual(z['cost'],min(trial))

    def test_hold_cost(self):
        p=f.Replay(self.asks,self.sales[:1],end=day(18))
        z=p.search(self.opts,1)['cap4']
        self.assertAlmostEqual(z['cost'],60.8*f.r.RATE+f.c.cost_at(5.,6))
        with self.assertRaises(ValueError):
            f.Replay(self.asks,self.sales[:1],end=day(19))

    def test_asks_cannot_be_sales(self):
        with self.assertRaises(ValueError):
            f.Replay(self.asks,[(self.asks[0],day(15))])
        p=f.Replay([],self.sales)
        self.assertFalse(p.search(self.opts,10))

    def test_budget_boundary(self):
        p=f.Replay(self.asks,self.sales)
        trial=p.search(self.opts,2)['cap4']
        z=p.required_cut(self.opts,2,'cap4',trial)
        self.assertGreater(z['cut'],0)
        self.assertAlmostEqual(z['at_limit']['margin'],0.)
        p.reprice(1.-z['cut']+.001)
        self.assertLess(p.search(self.opts,2)['cap4']['margin'],0)

    def test_optimistic_one(self):
        p=a.Residual(self.asks,0,1.)
        z=f.ideal_one(p,self.opts,a.SP)
        self.assertAlmostEqual(z['cap4']['max_face'],self.q['cap4']/f.r.RATE-60.8)
        self.assertTrue(z['cap4']['interval_possible'])

    def test_risk_ceiling(self):
        y=self.q['safe']*1.01
        weight=sum(w for t,w in self.q['probability'].items() if self.q['outcomes'][t]>=y-1e-8)
        self.assertGreaterEqual(weight,.50)
        self.assertLessEqual(y,self.q['cap4']+1e-8)

    def two(self, shift=0):
        rows = [[a.AUG,format(.16+i*.001+shift,'.7f'),3.,'CSFloat'] for i in range(8)]
        rows += [[a.WW,format(x+shift,'.7f'),3.,'CSFloat'] for x in (.381,.421)]
        return f.e.old.v.intake(rows,self.groups,self.schema,{'CSFloat'})

    def test_overlapping_windows_do_not_add_capacity(self):
        ten = [(x,day(12)) for x in self.two()]
        same = [(x,day(14)) for x in self.two()]
        first = (day(13),ten,self.opts[0])
        second = (day(15),same,self.opts[0])
        z = f.pair_capacity([first,second])
        self.assertEqual(z['pairs'],3)
        self.assertIsNone(z['best'])
        other = (day(15),[(x,day(13)) for x in self.two(.0001)],self.opts[0])
        w = f.pair_capacity([first,other])['best']
        self.assertAlmostEqual(w['weaker_margin'],self.q['cap4']-10*f.c.cost_at(3.,2))

    def test_calendar(self):
        ten = [(x,day(12)) for x in self.two()]
        z = f.calendar(self.asks,ten,self.opts,self.opts)
        self.assertEqual(len(z['windows']),21)
        self.assertEqual(z['disjoint']['eligible_windows_and_mixes'],7)
        self.assertIsNone(z['disjoint']['best'])
        self.assertEqual(z['positive_details']['13']['leave_one']['pass_count'],0)
        self.assertEqual(z['positive_details']['13']['pure']['filled_in_replay'],10)

    def test_pair_price_and_wear(self):
        p = a.Residual(self.asks,0,1.)
        self.bands[a.CS] = (.301,.483,('a','b'))
        pair = (a.SP,a.SP)
        full = f.ideal_slots(p,self.opts,pair)['cap4']
        self.assertAlmostEqual(full['max_face'],self.q['cap4']/f.r.RATE-50.8)
        self.assertFalse(f.ideal_slots(p,self.opts,pair,2.))
        u = f.wear_ceiling(p,self.opts,pair,2.)
        self.assertAlmostEqual(u['upper'],4.83-sum(
            x.wear+x.uncertainty for x in self.asks[:8]))
        self.assertIsNone(f.wear_ceiling(p,self.opts,pair,100.))
        with self.assertRaises(ValueError):
            f.ideal_slots(p,self.opts,())
        low = [row[:2]+[3.]+row[3:] for row in self.raw[:3]]
        z = f.pair_filter(p,self.opts,f.parse_sales(low,self.groups,self.schema,27))
        self.assertEqual(z['total'],2)
        self.assertEqual(z['by_gate']['cap4']['price'],2)
        self.assertEqual(z['by_gate']['cap4']['after_wear'],2)
        # A promising price must not override the wear bound.
        high = [[a.WW,format(.441+i*.001,'.7f'),3.,'CSFloat','2026-12-12'] for i in range(2)]
        y = f.pair_filter(p,self.opts,f.parse_sales(high,self.groups,self.schema,27))
        self.assertEqual(y['by_gate']['cap4'],dict(price=1,after_wear=0))
