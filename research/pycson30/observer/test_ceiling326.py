import unittest
from itertools import combinations,combinations_with_replacement
from collections import Counter
from ceiling326 import search,f,e

ROWS=[[f.BASE_UMP,'W',.455+i*.02,3.5+.2*i] for i in range(6)]+[[f.BASE_AUG,'W',.15+i*.008,4.50-.1*i] for i in range(5)]
NAMES=[t for t,(g,a,b,k) in f.ST['outputs'].items() if g in ('Gallery','CS20','Breakout') and k==2]
BOOK={t:[55+i,54+i,52+i,51+i,50+i] for i,t in enumerate(NAMES)}
KNOWN={t:[] for t in NAMES}
def brute(k,low):
    ans=dict(base=-1,stress=-1)
    for chosen in combinations(ROWS,10-k):
        face=sum(r[3] for r in chosen)
        wear=sum(r[2]/(.4 if r[0]==f.BASE_AUG else 1.) for r in chosen)
        for new in combinations_with_replacement(['Gallery','CS20','Breakout'],k):
            mix=Counter(new)
            mix.update(f.ST['inputs'][r[0]][0] for r in chosen)
            ts=[t for t in NAMES if f.ST['outputs'][t][0] in mix]
            l,h=wear+low/1000,wear+k
            rev=[0.,0.,0.]
            for t in ts:
                g,a,b,_=f.ST['outputs'][t]
                l=max(l,10*(.1505-a)/(b-a))
                h=min(h,10*(.3795-a)/(b-a))
                for j in range(3):
                    rev[j]+=mix[g]/20*.99*(.955647*BOOK[t][j+2]-.99)
            if l>=h:continue
            for key,m in [('base',1),('stress',1.01)]:
                maximum=(min(rev[0]-1,rev[1]-2e-7,rev[2])/m/(1+.05*14/365)-.35)/1.039-face
                ans[key]=max(ans[key],int(maximum*1000))
    return ans

class Check(unittest.TestCase):
    def test_enumeration(self):
        for k in [1,2]:
            for low in [0,50,200,500]:
                with self.subTest(k=k,low=low):
                    x=search(ROWS,BOOK,KNOWN,k,low)
                    self.assertEqual({t:x.get(t,{}).get('mills',-1) for t in ('base','stress')},brute(k,low))
    def test_duplicate(self):
        self.assertEqual(search(ROWS[:7]*2,BOOK,KNOWN,2),{'pool':7})
    def test_anonymous(self):
        self.assertNotIn('base',search(ROWS,KNOWN,KNOWN,1))
    def test_bounds(self):
        for k in [1,2]:
            with self.assertRaises(ValueError):search(ROWS,BOOK,KNOWN,k,k*1000+1)
    def test_stress_witnesses(self):
        # Preserve all witness checks on generated orders; no private report.
        for k in (1,2):
            prev=10**6
            for floor in (0,50,200,500):
                s=search(ROWS,BOOK,KNOWN,k,floor)['stress']
                self.assertLessEqual(s['mills'],prev)
                prev=s['mills']
                self.assertLess(s['wear_sum_min'],s['wear_sum_exclusive'])
                self.assertLess(s['next_margin'],0)
                self.assertGreaterEqual(s['net'][0],1)
                self.assertGreater(s['net'][1],0)
                self.assertGreaterEqual(s['net'][2],0)
