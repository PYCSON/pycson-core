"""Small exhaustive oracle. No solver used for the reference side."""
import unittest
from itertools import combinations
from collections import Counter
import market327 as m
from test_buyer320 import sample,names
f=m.f
def make(rows):return tuple(f.e.item(f.ST,r) for r in rows)
def oracle(base,pool,book,k,mode):
    best=None
    for slot in combinations(pool,k):
        for support in combinations(base,10-k):
            xs=slot+support
            if len({s.key for s in xs})!=10:continue
            mean=sum(s.norm/f.e.UNIT for s in xs)/10
            mix=Counter(f.ST['inputs'][s.skin][0] for s in xs)
            if len(mix)<2:continue
            legs=[]
            for n,levels in book.items():
                g,a,b,grade=f.ST['outputs'][n]
                if len(levels)<5 or g not in mix:continue
                low,high=f.e.target.EDGES[grade:grade+2]
                if low+(.0005 if grade else 0)<=a+(b-a)*mean<high-(.0005 if grade<4 else 0):
                    cash=[.99*(u*.98*.985*.99-.99) for u in levels[2:5]]
                    if cash[1]>=12:legs.append((mix[g]/20,cash))
            if len(legs)!=2*len(mix):continue
            income=[sum(w*c[i] for w,c in legs) for i in range(3)]
            if any(w*c[0]>.45*(income[1]+w*(c[0]-c[1]))+1e-10 for w,c in legs):continue
            cost=(sum(x.price for x in xs)*.001*1.039+.35)*(1+.05*14/365)
            if mode=='stress':cost*=1.01
            z=income[1]-cost if mode=='third' else min(income[0]-1,income[1]-2e-7,income[2])-cost
            if best is None or z>best:best=z
    return best

class Pricing(unittest.TestCase):
    def setUp(self):
        orig=sample()
        self.base=make(orig)
        self.book={n:[51,50,49,48,46] for n in names.values()}
        self.pool=make(orig+[[orig[2][0],'W',.437,2.599],[orig[8][0],'W',.188,3.015],
                             [orig[0][0],'W',orig[0][2],2.599]])
    def test_exhaustive(self):
        for k in (1,2):
            for mode in ('third','joint','stress'):
                with self.subTest(k=k,mode=mode):
                    expected=oracle(self.base,self.pool,self.book,k,mode)
                    got=m.solve(self.base,self.pool,self.book,k,mode)
                    self.assertAlmostEqual(got['best']['score'],expected,places=7)
                    ref=m.solve(self.base,self.pool,self.book,k,mode,reference=True)
                    self.assertAlmostEqual(ref['best']['score'],expected,places=7)
    def test_conflicts(self):
        self.assertIsNone(m.solve(self.base[:9],self.base[:2],self.book,2,'stress')['best'])
    def test_no_buyers(self):
        self.assertIsNone(m.solve(self.base,self.pool,{},1,'joint')['best'])
    def test_different_wear(self):
        book={n:[54,53,52,51,50] for n in names.values()}
        base=make([[f.BASE_UMP,'W',.451+.038*i,4.1-i*.05] for i in range(6)]+
                  [[f.BASE_AUG,'W',.151+.002*i,5.] for i in range(5)])
        pool=make([[f.BASE_UMP,'W',.845,.8],[f.BASE_AUG,'W',.333,1.1],
                   [f.BASE_UMP,'W',.48,4.],[f.BASE_AUG,'W',.164,4.25]])
        for k in (1,2):
            ref=oracle(base,pool,book,k,'stress')
            self.assertIsNotNone(ref)
            self.assertAlmostEqual(m.solve(base,pool,book,k,'stress')['best']['score'],ref,places=7)
