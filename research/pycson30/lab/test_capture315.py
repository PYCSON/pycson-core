from dataclasses import replace
from datetime import date
from unittest import TestCase
import capture315 as a
from test_sourcing315 import setup

s=a.s


class TestCapture(TestCase):
    def test_rank_and_missing(self):
        rows,book=setup()
        z,_=s.solve(rows,book,rank=4,guard=True)
        self.assertAlmostEqual(z['net'][3],51*s.C.sell-z['cost'])
        book[next(n for n in book if 'Dragonfire' in n)]=[59,57,55]
        self.assertIsNone(s.solve(rows,book,rank=4))
        self.assertIsNotNone(s.solve(rows,book))
        with self.assertRaises(ValueError):s.solve(rows,book,rank=4,events=1)
        with self.assertRaises(ValueError):s.solve(rows,book,rank=2)

    def test_different_winners(self):
        rows,book=setup()
        rows+=[replace(x,raw=x.raw+.01) for x in rows]
        for n in book:
            if 'Dragonfire' in n or 'Buzz Kill' in n:
                book[n]=[80.,72.,60.,14.]
        third,_=s.solve(rows,book)
        fourth,_=s.solve(rows,book,rank=4)
        self.assertGreater(third['net'][2],fourth['net'][2])
        self.assertGreater(fourth['net'][3],third['net'][3])
        self.assertLessEqual(fourth['peak'],.45)

    def test_early(self):
        rows,book=setup()
        pool=[replace(o,venue='proxy') for o in rows]
        sale=a.intake.Incoming(rows[0].title,rows[0].group,'public',10.,.239,0.,
                   .239,0.,True,'CSFloat',date(2026,12,24),10./(a.intake.r.carry(7)/s.HOLD))
        v=a.evaluate(pool,[sale],book)
        self.assertEqual(v['printed'],1)
        self.assertGreater(a.evaluate(pool,[],book)['q'][2],v['q'][2])
        self.assertIsNone(a.evaluate(pool,[sale,sale],book))
        with self.assertRaises(ValueError):a.evaluate(pool,[replace(sale,day=date(2026,12,26))],book)
        self.assertEqual(a.cutoff(rows+rows),a.cutoff(rows))
        self.assertEqual(a.select(rows,[sale]),[])
        small=replace(sale,face_usd=1.)
        self.assertEqual(a.select(rows,[small]),[small])

    def test_threshold(self):
        rows,b=setup()
        pool=[replace(x,venue='proxy') for x in rows]
        multiplier=a.intake.r.carry(7)/s.HOLD
        pair=[a.intake.Incoming(x.title,x.group,'public',5.*multiplier,.22+i*.001,0.,
               .22+i*.001,0.,True,'CSFloat',date(2026,12,24),5.) for i,x in enumerate(rows[:2])]
        for n in b:b[n]=[58,53,50,49]
        q=a.remainder(pool,pair,b,rank=4,guard=True)
        self.assertTrue(0<q['cut']<1)
        self.assertAlmostEqual((1-q['cut'])*q['other']+s.C.fixed+10*1.028*a.intake.r.carry(7),49*s.C.sell)
