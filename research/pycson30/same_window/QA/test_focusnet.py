"""Synthetic first-book ranking versus an independent exhaustive search."""
import random,sys,unittest
from fractions import Fraction as F
from itertools import combinations
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import focuswear as f


def oracle(prices,g,cost):
    face=F(cost,1000)
    spend=(max(5,face)*F('1.039')+F('.35'))*(1+F('.05')*14/365)
    spend-=max(0,5-face)*F('.985')*F('.99')
    values=[[F('.99')*(F(p,1000)*F('.94')*F('.985')*F('.99')-F('.99'))
             for p in row[2:]] for row in prices]
    w=[F(g,20)]*2+[F(10-g,20)]*2
    def total(col):
        return sum(a*b for a,b in zip(w,col))
    revenue=list(map(total,zip(*values)))
    ok=min(row[1] for row in values)>=12
    for i,row in enumerate(values):
        mix=[y[1] for y in values]
        mix[i]=row[0]
        ok=ok and w[i]*row[0]<=F('.45')*total(mix)
    def strict(x):
        return ok and revenue[0]>=1+x and revenue[1]>x and revenue[2]>=x
    a,b,c=[x-spend for x in revenue]
    return not strict(spend*F('1.01')),not strict(spend),not(ok and b>=-1),not ok,-b,-c,-a


def lot(i,cost=3000,wear=40,family=0,base=False):
    return SimpleNamespace(key=i,bucket=i,cost=cost,wear=F(wear,100),family=family,base=base)


def info(books):
    return dict(selection_rule=f.RULE,counts={},closest=[5]*4,
                bands=[dict(lo=str(F(a,100)),hi=str(F(b,100)),depth=[5]*4,prices=prices)
                       for a,b,prices in zip([32,40,45],[40,45,51],books)])


class TestNet(unittest.TestCase):
    def setUp(self):
        self.fixed=[lot(i,family=i%2,base=True) for i in range(8)]
        self.data=info([[[p]*5]*4 for p in (30000,32000,44000)])

    def test_exhaustive(self):
        rng=random.Random(437)
        for trial in range(48):
            def sample(i):
                return lot(i,rng.randint(100,600 if trial%4==0 else 6200),
                           rng.randrange(101),rng.randrange(2),i%3==0)
            fixed=[lot(i,300 if trial%4==0 else 3000,40,rng.randrange(2),True) for i in range(8)]
            pool=[sample(i) for i in range(8,20)]
            pool[3].bucket=pool[1].bucket
            pool[5].bucket=0
            books=[[sorted([rng.randint(10000,80000) for j in range(5)],reverse=True)
                    for k in range(4)] for band in range(3)]
            data=info(books)
            answers=[]
            for a,b in combinations(pool,2):
                ten=fixed+[a,b]
                if len({r.bucket for r in ten})!=10 or a.base and b.base:continue
                g=sum(r.family==0 for r in ten)
                if g in (0,10):continue
                mean=sum(r.wear for r in ten)/10
                for d in data['bands']:
                    if F(d['lo'])<=mean<F(d['hi']):
                        score=oracle(d['prices'],g,sum(r.cost for r in ten))
                        answers.append((score,a.cost+b.cost,sorted([a.key,b.key])))
            rng.shuffle(pool)
            out,pair,_=f.evaluate(data,fixed,fixed+pool,False)
            self.assertEqual(sorted(t.key for t in pair),min(answers)[2])
            self.assertEqual(out['selection']['compatible_pairs'],len(answers))

    def test_threshold_priority(self):
        def score(third,last):
            return f.policy([[60000,60000,third,third,last]]*4,5,29828)
        self.assertLess(score(37500,37500),score(47000,35800))  # stress
        self.assertLess(score(37000,37000),score(50000,31000))  # fourth
        self.assertLess(score(35500,35000),score(33000,33000))
        self.assertLess(score(33000,33000),f.policy([[150000]*5]+[[32000]*5]*3,5,29828))

    def test_rule_and_tie(self):
        pool=[lot(10),lot(9),lot(11,3100,93,1,True)]
        out,pair,_=f.evaluate(self.data,self.fixed,pool,False)
        self.assertEqual(sorted(r.key for r in pair),[9,11])
        self.assertTrue(out['selection']['changed'])
        del self.data['selection_rule']
        out,pair,_=f.evaluate(self.data,self.fixed,pool,False)
        self.assertNotIn('selection',out)
        self.assertEqual(sorted(r.key for r in pair),[9,10])
        self.data['selection_rule']='unknown'
        with self.assertRaises(ValueError):f.evaluate(self.data,self.fixed,pool,False)

    def test_compression(self):
        pool=[lot(i) for i in range(8,158)]
        out,pair,_=f.evaluate(self.data,self.fixed,pool,False)
        self.assertEqual(out['selection']['compatible_pairs'],11175)
        self.assertEqual(out['selection']['scored_groups'],1)
        self.assertEqual(sorted(r.key for r in pair),[8,9])
