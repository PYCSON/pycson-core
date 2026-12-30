"""Synthetic quotes only. Cross-check against explicit pair enumeration."""
from fractions import Fraction as F
from itertools import combinations, product
from pathlib import Path
import random
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import tape_bracket as tb
import verify


def row(i,t,p=1000):
    return tb.Quote(t,(i,),str(i),p,int(i>=8),F(2,5))


def oracle(rows,gap,span):
    # No window sweep. Enumerate all choices of eight pairs and two singles.
    pairs = {}
    for a,b in product(rows,repeat=2):
        if (a.bucket == b.bucket and a.key == b.key and b.price <= a.price
                and gap <= b.t-a.t <= span):
            pairs.setdefault(a.bucket,[]).append((a,b))
    result = {}
    for keys in combinations(pairs,8):
        free = [r for r in rows if r.bucket not in keys]
        for choice in product(*(pairs[k] for k in keys)):
            start = min(a.t for a,b in choice)
            end = max(b.t for a,b in choice)
            latest = min(b.t for a,b in choice)-gap
            if end-start>span or max(a.t for a,b in choice)>latest:
                continue
            for x,y in combinations(free,2):
                if x.bucket==y.bucket or max(end,x.t,y.t)-min(start,x.t,y.t)>span:
                    continue
                ten = [a for a,b in choice]+[x,y]
                if not 0 < sum(r.family for r in ten) < 10:
                    continue
                if not tb.LOW <= sum(r.wear for r in ten) < tb.HIGH:
                    continue
                value = sum(r.price for r in ten)
                for key in ['ten_any_time']+(['ten_before'] if max(x.t,y.t)<=latest else []):
                    result[key] = min(result.get(key,value),value)
    return result


class TapeBracket(unittest.TestCase):
    def setUp(self):
        self.rows = [row(i,t) for t in [0,10] for i in range(8)]

    def test_boundaries_and_late_discount(self):
        data = self.rows+[row(8,0),row(9,0),row(9,1,500)]
        q = tb.inspect([data],10,10)
        self.assertEqual(q['lower_mills']['ten_before'],10000)
        self.assertEqual(q['lower_mills']['ten_any_time'],9500)
        self.assertEqual(q['overlap_clusters'],1)
        self.assertFalse(tb.inspect([data],11,11)['lower_mills'])

    def test_no_substitution(self):
        for r in [row(7,10,1001),row(7,10)._replace(key='other'),row(6,10),row(7,9)]:
            self.assertFalse(tb.inspect([self.rows[:-1]+[r]],10,20)['lower_mills'])
        self.assertFalse(tb.inspect([self.rows[:8],self.rows[8:]],10,10)['lower_mills'])

    def test_no_shared_cut(self):
        rows = self.rows[:-1]+[row(7,11)]
        rows[7] = row(7,1)
        self.assertFalse(tb.inspect([rows],10,11)['lower_mills'])

    def test_wear_and_limit(self):
        rows = [q._replace(wear=tb.HIGH/8) for q in self.rows]
        self.assertEqual(tb.inspect([rows],10,10)['lower_mills'],{'eight':8000})
        with self.assertRaises(ValueError):
            tb.inspect([self.rows],10,10,limit=0)

    def test_stream(self):
        h = [(i,1,t,'traffic','',1) for i,t in enumerate([0,8000,16001,17000,18000,19000])]
        h.append((8,1,17400,'disconnected','',0))
        self.assertEqual(list(tb.brackets(h)),[(0,8000),(16001,17000),(18000,19000)])

    def test_random(self):
        rng = random.Random(73)
        seen = 0
        for _ in range(500):
            rows = [row(i,rng.randrange(4),rng.randrange(6,10)) for i in range(9)]
            rows += [row(i,rng.randrange(6,11),rng.randrange(4,8)) for i in range(9)]
            rows += [row(9,rng.randrange(12)),row(8,rng.randrange(12),1)]
            rng.shuffle(rows)
            got = tb.inspect([rows],4,9)['lower_mills']
            expected = oracle(rows,4,9)
            seen += bool(expected)
            self.assertEqual({k:v for k,v in got.items() if k.startswith('ten_')},expected)
        self.assertGreater(seen,10)

    def test_weighted_price_floor(self):
        for mills in [12000,25005,40123]:
            for stress in [False,True]:
                cost = (F(mills,1000)*F('1.039')+F('.35'))*verify.CARRY
                if stress:cost *= F('1.01')
                for i,v in enumerate(tb.necessary(mills,stress)):
                    target = cost + int(i==0)
                    def upper(n):
                        return (F(n,2000)*F('.985')*F('.99')**3/verify.FX-F('.99'))
                    self.assertLessEqual(upper(v-1),target)
                    self.assertGreaterEqual(upper(v),target)
                    self.assertLessEqual(verify.payouts(v//20),upper(v))


if __name__ == '__main__':
    unittest.main()
