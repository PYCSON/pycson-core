import itertools
import unittest

import ladder314 as l
import test_ladder314 as previous


class MixedChecks(unittest.TestCase):
    def test_mixed_against_exhaustion_and_two_residuals(self):
        # 11 distinct skins, 14 quotes. Some dual-listed with different prices.
        items,exits,book=previous.DepthChecks().sample()
        quotes=[l.ro.Row(r.group,(*r.key,site),r.price*scale,r.wear)
                for i,r in enumerate(items[:-1])
                for site,scale in (('W',.05),('Market',.16))
                if i<3 or (i%2==0)==(site=='W')]
        best=l.solve(quotes,exits,book,k=1,mixed=True)
        def score(pick):
            paid={s:sum(r.price for r in pick if r.key[-1]==s) for s in ('W','Market')}
            total=sum(l.ro.cost(v,0) for v in paid.values())-.99
            return 42*l.c.SELL-total
        brute=max(score(pick) for pick in itertools.combinations(quotes,10)
                  if len({r.key[:-1] for r in pick})==10)
        self.assertAlmostEqual(best['score'],brute,places=6)
        self.assertEqual(set(best['paid']),{'W','Market'})
        self.assertTrue(all(p<5/1.03 for p in best['paid'].values()))

    def test_nine_skins_two_prices_cannot_fill_ten(self):
        rows,exits,book=previous.DepthChecks().sample()
        quotes=[l.ro.Row(r.group,(*r.key,s),r.price,r.wear)
                for r in rows[:9] for s in ('W','Market')]
        self.assertIsNone(l.solve(quotes,exits,book,k=1,mixed=True))
