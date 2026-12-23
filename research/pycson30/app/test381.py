import unittest,random,itertools
from types import SimpleNamespace
from cycle381 import *
from static381 import indexed,exit_bound
from scarcity381 import verify

def draw(stake=20,lo=15,hi=31):
    return Game(stake*UNIT,((900,lo*UNIT),(900,hi*UNIT)))

class Cases381(unittest.TestCase):
    def test_one(self):
        g=draw()
        m=paths(g,g.minimum,1)
        self.assertAlmostEqual(m['net'],settled(20,3,1))
        self.assertEqual(m['loss'],.5)
    def test_continue(self):
        self.assertEqual(paths(draw(),2000,3)['reach'],[1.,.5,.5])
        self.assertEqual(paths(draw(),2499,2)['reach'][1],.5)
        self.assertEqual(paths(draw(),2500,2)['reach'][1],1.)
        self.assertEqual(paths(draw(),2500,2,.5)['reach'][1],.5)
    def test_zero(self):
        self.assertEqual(paths(draw(),2000,4,0)['net'],paths(draw(),2000,1)['net'])
        self.assertEqual(threshold(draw(),3),0)
        self.assertIsNone(threshold(draw(30),5))
    def test_liquidity(self):
        with self.assertRaises(ValueError):optimum(draw(lo=11),3)
        with self.assertRaises(ValueError):paths(draw(),1999,2)
        with self.assertRaises(ValueError):paths(draw(),2000,3,1.01)
        with self.assertRaises(ValueError):paths(draw(),2000,3,delay=0)
    def test_brute(self):
        g=draw(20,19,24)
        for rho in (.25,.8,1):
            for n in range(1,5):
                b=max(paths(g,c,n,rho)['net'] for c in range(2000,2302))
                self.assertAlmostEqual(optimum(g,n,rho)['net'],b)
        r=threshold(g,5)
        self.assertTrue(0<r<1)
        self.assertAlmostEqual(optimum(g,5,r)['net'],0)
    def test_rounding(self):
        self.assertEqual(ceilcent(3*CENT+1),4)
        self.assertEqual(ceilcent(3*CENT),3)
        self.assertEqual(ceilcent(-CENT+1),0)
        self.assertAlmostEqual(float(exit_bound(F('53.66506'),F('4.0685'))),-.799116306)
    def test_dual(self):
        rng=random.Random(37)
        for j in range(10):
            rows=[SimpleNamespace(col=i%2,asset=i,price=rng.randrange(100,2300),w=F(rng.randrange(1,99999),100001))for i in range(14)]
            charges={i:rng.randrange(1000) for i in range(7)}
            bound=indexed(rows,charges)
            for inc in (0,1):
                for low in (1,2,3,4,5,6,7):
                    lhs=bound({0:5,1:5},F(low),F(low+1),inc)
                    for xs in itertools.combinations(rows,10):
                        if sum(t.col for t in xs)!=5 or not low<=sum(t.w for t in xs)<=low+1:continue
                        cost=F(103*sum(t.price+inc*charges.get(t.asset,0)for t in xs),100000)
                        self.assertLessEqual(lhs,cost)
        with self.assertRaises(ValueError):verify({},None,{'bogus':-1})
    def test_replay(self):
        import test38
        helper=test38.Test38()
        d=helper.snap('Cla_Normal')
        s=d['samples'][0]
        d0=s['frame']['d']
        extra=next(v for v in d0.values() if 'Falak' in v[1])
        d0[str(max(map(int,d0))+1)]=[extra[0],extra[1],'0.59418']
        d['samples']+=[helper.later(s),helper.later(s,40)]
        out=history(d)
        self.assertTrue(out[1]['confirmed'])
        self.assertEqual(out[2]['spent'],10)
        self.assertFalse(out[2]['confirmed'])
        d['samples']=[s,helper.later(s,31)]
        self.assertFalse(history(d)[-1]['confirmed'])
if __name__=='__main__':unittest.main()
