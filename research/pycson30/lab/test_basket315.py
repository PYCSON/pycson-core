"""No keys or network. Synthetic mixes only."""
import unittest
from itertools import combinations
import basket315 as b
import coverage315 as c


def material(k,i,price=5.):
    return b.Offer(k,.211+.001*i,price,'W')


class Basket(unittest.TestCase):
    def setUp(self):
        self.rows=[material(k,i,5.1+.03*i) for k,n in [('P',6),('M',4)] for i in range(n)]
        self.book={n:[55.,54.,53.,51.] for n in b.B['outputs']}

    def test_exhaustive(self):
        other=[b.Offer('P',self.rows[0].raw,4.9,'Market'), b.Offer('X',.22,4.6,'outside'),
               b.Offer('F',.21,4.5,'W'), b.Offer('F',.21+5e-8,4.2,'outside',err=1e-7)]
        rows=self.rows+other
        candidate=[]
        for group in combinations(rows,10):
            try:
                candidate.append(b.ledger(group,self.book,.2)['net'][2])
            except ValueError:
                continue
        plan,_=b.solve(rows,self.book,.2)
        self.assertAlmostEqual(plan['net'][2],max(candidate))

    def test_no_reuse(self):
        rows=self.rows[:9]+[b.Offer('M',self.rows[-2].raw+1e-8,1.,'outside',err=b.TOL)]
        self.assertIsNone(b.solve(rows,self.book))

    def test_unknown(self):
        for t in self.book:
            self.book[t]=self.book[t][:2]
        self.assertIsNone(b.solve(self.rows,self.book))
        self.assertIsNone(c.capacity(self.rows,self.book,1))

    def test_no_future(self):
        rec=[dict(name=b.N[x.k],wear=x.raw,paid_usd=x.price,acquired='2026-11-01T12:00:01+08:00',
                  usable='2026-11-06T12:00:00+08:00') for x in self.rows[:8]]
        with self.assertRaises(ValueError):
            b.as_core(rec,'2026-11-08T12:00:00+08:00')
        held=b.as_core(rec,'2026-11-08T12:00:01+08:00')
        self.assertIsNone(b.refill(self.rows[8:],self.book,held)['worst_single_loss'])
        self.assertIsNotNone(b.refill(self.rows[8:]+[material('M',9)],self.book,held)['worst_single_loss'])
        rec[0]['usable']='2026-11-11T00:00:00+08:00'
        with self.assertRaises(ValueError):
            b.as_core(rec,'2026-11-10T12:00:00+08:00')

    def test_threshold(self):
        f=b.required(self.rows,self.book,-1)['fraction']
        self.assertTrue(0<f<1)
        for step in (-.00001,.00001):
            plan,_=b.proxy(self.rows,self.book,f+step)
            self.assertGreater((plan['net'][2]+1)*step,0)
        self.assertLess(f,b.required(self.rows,self.book,0)['fraction'])
        self.assertLess(f,b.required(self.rows,self.book,-1,rank=4)['fraction'])

    def test_capacity(self):
        self.assertIsNone(c.capacity(self.rows,self.book))
        pool=self.rows+[material(k,i+8,5.5) for k,n in [('P',6),('M',4)] for i in range(n)]
        seq=c.distinct(pool,self.book)
        self.assertAlmostEqual(c.capacity(pool,self.book),sum(seq)/2)
        self.assertAlmostEqual(c.capacity(pool,self.book,flex=True),sum(seq)/2)
        with self.assertRaises(ValueError):
            c.capacity(pool+self.rows,self.book)

    def test_consumption(self):
        z=c.two_exits(self.book,[1.,2.])
        self.assertAlmostEqual(z['overlap_probability'],.26)
        self.assertAlmostEqual(z['pair_depth_loss'],.26*2*b.C.sell)
        self.assertAlmostEqual(z['joint_mean']-z['separate_mean'],.495)
        book={n:v[:3] for n,v in self.book.items()}
        self.assertIsNone(c.two_exits(book,[1.,2.]))

    def test_fees_once(self):
        parts=[b.Offer(x.k,x.raw,x.price,'core',7) for x in self.rows]
        plan=b.ledger(parts,self.book)
        self.assertAlmostEqual(plan['cost'],.99+sum(x.price for x in parts)*(1+.05*21/365))
        self.assertAlmostEqual(b.ledger(self.rows,self.book)['cost'],
                               b.app.expense({'W':sum(x.price for x in self.rows)}))
