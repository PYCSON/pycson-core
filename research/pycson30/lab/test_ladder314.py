from itertools import combinations
import unittest
import ladder314 as engine


class DepthChecks(unittest.TestCase):
    def sample(self):
        items=[engine.ro.Row(g,(g,i),.75+(.21*i)+(.15 if g=='B' else 0),.19+.02*i)
               for g in 'AB' for i in range(6)]
        exits={g:[(g+str(i),0,1) for i in range(2)] for g in 'AB'}
        books={g+str(i)+' (Field-Tested)':[42.,40.,37.-i-2*(g=='B')] for g in 'AB' for i in range(2)}
        return items,exits,books

    def test_real_coupons(self):
        items,exits,books=self.sample()
        for k in (0,1,2,3):
            for frac in (0.,.5,.91,1.):
                best=engine.solve(items,exits,books,3,True,k,frac)
                def objective(pick):
                    pay=sorted((x.price for x in pick),reverse=True)
                    cost=engine.ro.cost(sum(pay)-sum(pay[:k])*frac,0.)
                    return min(39.*engine.c.SELL,
                        sum((36.5-2*(x.group=='B'))*engine.c.SELL/10 for x in pick))-cost
                self.assertAlmostEqual(best['score'],max(map(objective,combinations(items,10))),places=6)

    def test_incomplete_exit(self):
        r,e,b=self.sample()
        b['A0 (Field-Tested)'].pop()
        self.assertIsNone(engine.solve(r,e,b))
        self.assertIsNotNone(engine.solve(r,e,b,1))
        self.assertIsNone(engine.solve(r,e,b,1,without=('B',)))

    def test_minimum_and_concentration(self):
        r,e,b=self.sample()
        b['A0 (Field-Tested)']=[36.,30.,.01]
        self.assertIsNone(engine.solve(r,e,b,3,True))
        b['A0 (Field-Tested)']=[1000.]*3
        self.assertIsNone(engine.solve(r,e,b,3,True))
        self.assertIsNotNone(engine.solve(r,e,b))

    def test_variable_number_of_outputs(self):
        r,e,b=self.sample()
        e['B'].append(('B2',0,1))
        b['B2 (Field-Tested)']=[42.,40.,35.]
        out=engine.solve(r,e,b)
        self.assertEqual(len(out['depth']),5)
        self.assertAlmostEqual(sum(row[0] for row in out['depth'].values()),1.)
        self.assertEqual([None,None],out['net'][3:])
