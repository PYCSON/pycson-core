"""Offline checks for same-pair and residual rank requirements."""
import unittest
from fractions import Fraction as F
from random import Random

if __package__:
    from .rank_limit import evaluate
else:
    from rank_limit import evaluate


class TestRanks(unittest.TestCase):
    def test_never_borrow_a_cheap_pair(self):
        out = evaluate([(6, 2000), (7, 5000)], [None, [[30000, 25000, 20000]]*4])
        self.assertEqual(out['supported_pairs'], 1)
        self.assertEqual(out['limits']['stage']['purchase_cents'], 5000)
        self.assertEqual(evaluate([], [])['limits'], {})

    def test_no_join_of_best_columns(self):
        books = [[[50000, 45000, 1000]]*4, [[20000, 19000, 18000]]*4]
        limits = evaluate([(6, 4000), (8, 4000)], books)['limits']
        self.assertEqual(limits['stage']['gallery'], 6)
        self.assertEqual(limits['strict']['gallery'], 8)
        self.assertEqual(limits['stress']['gallery'], 8)
        self.assertTrue(limits['strict']['inclusive'])

    def test_strict_equality(self):
        x = evaluate([(7, 4500)], [[[90000, 20000, 20000]]*4])['limits']
        self.assertFalse(x['strict']['inclusive'])
        self.assertTrue(x['stage']['inclusive'])

    def test_malformed(self):
        for ladders in ([], [[[3,2,1]]*3], [[[300,200,True]]*4], [[[1,2,3]]*4]):
            with self.assertRaises(ValueError):
                evaluate([(8, 4900)], ladders)

    def test_random_against_direct_thresholds(self):
        rng = Random(775)
        for _ in range(200):
            p = [(rng.randint(6,8), rng.randint(3000,6000)) for _ in range(4)]
            books = [[sorted(rng.sample(range(10000,70000),3), reverse=True) for _ in range(4)]
                     for _ in p]
            result = evaluate(p, books)['limits']
            for key, item in result.items():
                def possible(rate):
                    for (g, cents), bids in zip(p, books):
                        s = (cents*F(1039,100000)+F(35,100))*F(3657,3650)
                        if key == 'stress':
                            s *= F(101,100)
                        ev = [sum(F(bids[j][k],2000) for i in range(10)
                                  for j in ((0,1) if i<g else (2,3)))/rate-s for k in range(3)]
                        if (ev[1]>=-1 if key=='stage' else ev[0]>=1 and ev[1]>0 and ev[2]>=0):
                            return True
                    return False
                cap = F(*item['fx_ratio'])
                self.assertTrue(possible(cap-F(1,10**9)))
                self.assertEqual(possible(cap), item['inclusive'])
                self.assertFalse(possible(cap+F(1,10**9)))
