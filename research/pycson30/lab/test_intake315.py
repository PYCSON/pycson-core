"""Small exhaustive and regression checks. No private or external data."""
import datetime as dt
import unittest
from dataclasses import replace
from itertools import combinations, combinations_with_replacement

import intake315 as i
import refill315 as f

s=i.s
NOW=dt.date(2026,12,26)
T=s.P90+' (Field-Tested)'
N={s.P90:'Glove'}
D={s.P90:(0.,.75)}


def book():
    return {k:[65.,61.,60.,57.] for k in s.rv.OUTPUTS}


def lots():
    return [s.Lot(T if j<6 else 'StatTrak™ MP7 | Abyssal Apparition (Field-Tested)',
                  'Glove' if j<6 else 'Dreams & Nightmares',('W','Market','proxy')[j%3],5.5+j/10.,
                  .231+j/500,0.,.75*(.231+j/500)) for j in range(11)]


class Intake(unittest.TestCase):
    def test_types(self):
        row=[T,'0.180001',5.,'Aim',NOW.isoformat()]
        x=i.parse(row,N,D,NOW)
        self.assertAlmostEqual(x.wear,.180001/.75)
        self.assertGreater(x.err,1.e-6)
        for key,bad in [(0,T[10:]),(1,.180001),(1,'0.1800'),(1,'0.150000'),
                         (2,float('nan')),(2,False),(3,'CSFloat'),(4,'2026-12-25')]:
            changed=row[:]
            changed[key]=bad
            with self.assertRaises(ValueError):
                i.parse(changed,N,D,NOW)

    def test_no_cross_ledger(self):
        a=[T,'0.180001',5.,'Aim',NOW.isoformat()]
        h=[T,'0.18000122',4.,'CSFloat','2026-12-20']
        _,_,x,y,v=i.prepare([x for x in lots() if x.venue!='proxy'],[a,a],[h],D,NOW)
        self.assertEqual((len(x),len(y)),(1,0))
        self.assertEqual(v['asks']['internal'],1)
        self.assertEqual(v['sales']['matched'],1)
        with self.assertRaises(ValueError):
            i.parse(h[:-1]+['2026-12-19'],N,D,NOW,True)
        with self.assertRaises(ValueError):
            i.optimize([],x,book())

    def test_overlap_chain(self):
        # A fresh interval connects two other intervals. Each edge alone
        # cannot justify two independent units in this conservative screen.
        rows=[i.parse([T,t,6.,'SIH',NOW.isoformat()],N,D,NOW)
              for t in ('0.180000','0.180002','0.180004')]
        self.assertFalse(rows[0].overlaps(rows[-1]))
        self.assertEqual(i.unique_to(rows[1:],rows[:1])[1]['matched'],2)
        self.assertEqual(len(i.unique_to(rows,[])[0]),1)

    def test_price_cell(self):
        x,y=lots()[:2]
        y=replace(y,raw=.221,wear=.221/.75)
        self.assertEqual(len(f.menu([x,y],[],[],D)),1)
        self.assertEqual(len(f.menu([x,y],[],[],D,True)),2)

    def test_sale_billing_and_cap(self):
        h=[i.parse([T,t,1.,'CSFloat',NOW.isoformat()],N,D,NOW,True)
           for t in ('0.182100','0.183100')]
        z,_=i.optimize(lots(),h,book(),1,fee=.03,flat=.2)
        self.assertEqual(z['printed'],1)
        self.assertAlmostEqual(z['printed_paid'],1.23*i.r.carry(7))
        z,_=i.optimize(lots(),h,book(),0,fee=.03,flat=.2)
        self.assertEqual(z['printed_paid'],0.)
        with self.assertRaises(ValueError):
            i.savings(z,dict(z,mix={}))

    def test_no_unobserved_copy(self):
        self.assertIsNone(i.optimize(lots()[:9],[],book()))

    def test_refill_exhaustive(self):
        rows=lots()
        rows.append(replace(rows[1],venue='proxy',face=4.3))
        offers=[f.Floor(T,'Glove',c,u,u+.0001) for c,u in
                [(4.,.25),(3.,.49),(2.8,.92)]]
        b=book()
        # At these endpoints, lower normalized wear always suffices.
        for n in (1,2):
            ref=-1.e8
            for a in combinations(rows,10-n):
                if list(s.conflicts(a)):
                    continue
                for extra in combinations_with_replacement(offers,n):
                    if sum(x.wear for x in a)+sum(x.lo for x in extra)>2.99:
                        continue
                    w=sum(x.face for x in a if x.venue=='W')
                    m=sum(x.face for x in a if x.venue=='Market')
                    cost=s.C.cost([x for x in (w,m) if x])+s.HOLD*(
                        sum(x.face for x in a if x.venue=='proxy')+1.02*sum(x.price for x in extra))
                    ref=max(ref,60*s.C.sell-cost)
            ans=f.solve(rows,offers,b,n)
            self.assertAlmostEqual(ans['score'],ref,places=6)
            self.assertLessEqual(ans['low'],ans['high']+1.e-9)

    def test_break_even(self):
        offers=[f.Floor(T,'Glove',9.,.21,.29)]
        b=book()
        for t in b:
            b[t]=[60.,60.,60.,55.]
        z=f.threshold(lots(),offers,b,2,True)
        self.assertTrue(0.<z['cut']<1.)
        self.assertAlmostEqual(z['score'],0.,places=6)
        self.assertLess(f.solve(lots(),offers,b,2,z['cut']-.001,True)['score'],0.)
        with self.assertRaises(ValueError):
            f.solve(lots(),offers,b,3)
