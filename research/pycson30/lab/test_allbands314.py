"""Brute-force safety checks of multi-wear optimistic screens."""
from fractions import Fraction as F
from itertools import combinations
from random import Random
import unittest
import numpy as np
import allbands314 as a


class EnvelopeTests(unittest.TestCase):
    def test_best_six_sorted_and_small_sets(self):
        rng=Random(3143)
        for n in (2,6,15,100):
            rows=[(rng.uniform(.1,60),rng.random()) for _ in range(n)]
            table=a.six(rows)
            for t,line in zip(a.T,table):
                ref=sorted([a.BUY*p+t*w for p,w in rows]+[np.inf]*6)[:6]
                np.testing.assert_allclose(sorted(line),ref)

    def test_exact_boundaries(self):
        out={'a':[('x',F(0),F(45))]}
        book={'x ('+g+')':20000+1000*i for i,g in enumerate(a.GRADES)}
        self.assertIn((F(1),F(1)),a.bands(out))
        for point,level in [(F(0),0),(F(7,45),1),(F(15,45),2),(F(38,45),3),(F(1),4)]:
            self.assertAlmostEqual(a.payouts(out,book,point)['a'],(20+level)*a.SELL/10)

    def test_mixed_wear_and_free_slot(self):
        names=['The Clutch Collection','The Fever Collection','The Kilowatt Collection']
        outputs={k:[(k+'X',F(0),F(100)),(k+'Y',F(6),F(65))] for k in names}
        rng=Random(317)
        for _ in range(4):
            offers={k:[(rng.uniform(.5,8),rng.random()) for j in range(4)] for k in names}
            data=[(k,p,w) for k,rs in offers.items() for p,w in rs]
            book={label+' ('+g+')':rng.randrange(13000,135000)
                  for items in outputs.values() for label,l,h in items for g in a.GRADES}
            checked=a.run(offers,outputs,book,True)
            for n,key in [(10,'all'),(9,'Fever_1_0.150'),(8,'Fever_2_0.150')]:
                for picked in combinations(data,n):
                    sample=picked+((names[1],0.,.15),)*(10-n)
                    m=sum(w for k,p,w in sample)/10
                    ev=-.99-a.SITE
                    for k,p,w in sample:
                        for label,lo,hi in outputs[k]:
                            out=float(lo)+m*float(hi-lo)
                            ix=sum(out>=cut for cut in a.CUTS)
                            ev+=book[label+' ('+a.GRADES[ix]+')']/1000*a.SELL/20
                        ev-=a.BUY*p
                    self.assertLessEqual(ev,checked['upper'][key][0])

    def test_incomplete_and_too_low_do_not_count(self):
        outs={'x':[('a',F(0),F(100)),('b',F(0),F(100))]}
        for price in (0,11000):
            self.assertFalse(a.payouts(outs,{'a (Factory New)':50000,'b (Factory New)':price},F(0)))


if __name__=='__main__':unittest.main()
