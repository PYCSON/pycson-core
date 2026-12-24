from itertools import combinations
from unittest import TestCase
import frontier314 as f
import test_ladder314


class Frontier(TestCase):
    def test_fixed_count_and_solver(self):
        rows,ex,book=test_ladder314.DepthChecks().sample()
        for i in (4,5,6):
            target={'A':i,'B':10-i}
            win=f.l.solve(rows,ex,book,1,allocation=target,detail=True)
            self.assertEqual(win['mix'],target)
            brute=min(f.l.ro.cost(sum(x.price for x in pick),0.) for pick in combinations(rows,10)
                      if sum(x.group=='A' for x in pick)==i)
            self.assertAlmostEqual(win['cost'],brute)
            self.assertIsNone(win['net'][3])
        self.assertIsNone(f.l.solve(rows[:9],ex,book,k=1,allocation={'A':5,'B':5}))

    def test_inverse_is_not_observed_depth(self):
        items,ex,book=test_ladder314.DepthChecks().sample()
        rows=[f.l.ro.Row(x.group,x.key,3.,x.wear) for x in items]
        books={n:[34.] for n in book}
        t=f.first_threshold(rows,ex,books,2)
        self.assertAlmostEqual(t['winner']['score'],1.)
        self.assertIsNone(t['winner']['net'][2])
        self.assertAlmostEqual(f.l.ro.cost(24.+t['pair_cap'],0.),34.*f.c.SELL-1.)
        self.assertTrue(0<t['discount']<1)
