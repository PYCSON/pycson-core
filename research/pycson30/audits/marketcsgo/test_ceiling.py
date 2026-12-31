import json
import unittest
from itertools import product
import ceiling as c


def sample():
    pages = {n: dict(read_ms=[1, 2, 3], total=7, levels=[[9000, 2], [8800, 3], [8300, 1]])
             for n in c.NAMES}
    return dict(usd=dict(time=1, read_ms=[1000, 1200], rows={n: [9000, 7] for n in c.NAMES}),
                pages=pages)


class Check(unittest.TestCase):
    def test_tail_is_unknown_even_with_large_total(self):
        out = c.ladder(500, [[700, 1], [600, 1], [500, 1]])
        x, y, z = out["after_strongest_ranks_2_3_4"]
        self.assertEqual(x["gross_mills"], 500)
        self.assertEqual([y["missing"], z["missing"]], [1, 2])
        self.assertNotIn("gross_mills", z)

    def test_one_loss(self):
        out = c.audit(sample())
        first = out["products"][c.NAMES[0]]
        self.assertEqual(first["after_strongest_ranks_2_3_4"][-1]["excess_at_price"], 0)
        self.assertEqual(first["fifth_if_one_top_unit_lost"]["gross_mills"], 8300)
        self.assertEqual(out["verified_buyers"], [0]*4)
        self.assertFalse(out["lock_allowed"])
        self.assertIsNone(out["net_ev_usd"])

    def test_other_capture_cannot_fill_depth(self):
        d = sample()
        d["usd"]["rows"][c.NAMES[0]] = [20000, 100]
        d["pages"][c.NAMES[0]].update(total=3, levels=[[700, 3]])
        item = c.audit(d)["products"][c.NAMES[0]]
        self.assertFalse(item["same_numbers_as_separate_table"])
        self.assertEqual(item["after_strongest_ranks_2_3_4"][-1]["status"], "insufficient_total")

    def test_invalid(self):
        for levels in ([], [[1, 0]], [[3, 1], [3, 1]], [[2, 1], [3, 1]],
                       [[True, 2]], [[1, 1.0]], [[1, 8]]):
            with self.assertRaises(ValueError):
                c.ladder(7, levels)
        with self.assertRaises(ValueError):
            json.loads('{"a":1,"a":1}', object_pairs_hook=c.pairs)
        for update in ({"read_ms": [3, 1, 2]}, {"seller": 3}, {"total": False}):
            d = sample()
            d["pages"][c.NAMES[0]].update(update)
            with self.assertRaises(ValueError):
                c.audit(d)
        d = sample()
        d["pages"]["other"] = d["pages"].pop(c.NAMES[0])
        with self.assertRaises(ValueError):
            c.audit(d)

    def test_exhaustive(self):
        # All 3-tier quantities 1..5, 0..3 omitted, zero or one top loss.
        for a,b,d,tail in product(range(1,6),range(1,6),range(1,6),range(4)):
            prices = [900]*a+[700]*b+[500]*d+[400]*tail
            r = c.ladder(len(prices), [[900,a],[700,b],[500,d]])
            for k, cell in enumerate(r["after_strongest_ranks_2_3_4"]+
                                     [r["fifth_if_one_top_unit_lost"]], 3):
                if k > len(prices):
                    self.assertEqual(cell["status"], "insufficient_total")
                elif prices[k-1] == 400:
                    self.assertEqual(cell["status"], "tail_needed")
                    self.assertNotIn("gross_mills", cell)
                else:
                    self.assertEqual(cell["gross_mills"], prices[k-1])
                    self.assertEqual(cell["excess_at_price"], sum(p>=prices[k-1] for p in prices)-k)


if __name__ == "__main__":
    unittest.main()
