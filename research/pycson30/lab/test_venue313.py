import unittest
from dataclasses import replace
from venue313 import Offer, choose, cost


class VenueTests(unittest.TestCase):
    def setUp(self):
        self.rows = [Offer((i,), str(i % 2), "X", 3., .34, 4.) for i in range(10)]

    def test_ten_and_cost(self):
        indices, net, bound = choose(self.rows,3,4)
        self.assertEqual(len(indices),10)
        self.assertAlmostEqual(net,40-cost({"X":30}))
        self.assertAlmostEqual(net,bound)

    def test_same_piece_cannot_fill_twice(self):
        self.assertIsNone(choose(self.rows[1:] + [replace(self.rows[1],venue="Y")],3,4))

    def test_platform_charge_can_reverse_price_order(self):
        a = self.rows + [replace(self.rows[0],venue="Y",price=2.9)]
        indices, net, _ = choose(a,3,4)
        self.assertNotIn(10,indices)
        alt, lower, _ = choose(a,3,4,required={"Y"})
        self.assertIn(10,alt)
        self.assertAlmostEqual(lower,40-cost({"X":27,"Y":2.9}))
        self.assertLess(lower,net)

    def test_two_discounts_share_one_fee(self):
        a = self.rows + [replace(r,venue="Y",price=2.7) for r in self.rows[:2]]
        indices, net, _ = choose(a,3,4)
        self.assertEqual(len(set(indices) & {10,11}),2)
        self.assertAlmostEqual(net,40-cost({"X":24,"Y":5.4}))

    def test_invalid_or_infeasible(self):
        self.assertIsNone(choose(self.rows,4,5))
        self.assertIsNone(choose(self.rows,3,4,cap=4))
        self.assertIsNone(choose(self.rows,3,4,required={"Y"}))
        with self.assertRaises(ValueError):
            choose(self.rows + [replace(self.rows[0],wear=.44)],3,4)
        with self.assertRaises(ValueError):
            choose([replace(self.rows[0],price=float("nan"))],3,4)


if __name__ == "__main__":
    unittest.main()
