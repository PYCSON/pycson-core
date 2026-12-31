"""Independent exhaustive first-book checks on synthetic materials and orders."""
from test_focuswear import rows,screen
from test_focusnet import lot
import focusfloor as f
from fractions import Fraction as F
from itertools import combinations
import unittest,random


class TestFloor(unittest.TestCase):
    def test_ends(self):
        b=[lot(i) for i in range(8)]
        self.assertEqual(f.minimum(b),F(395,1000))
        c=[['301/1000',[4,5,5,5]],['2/5',[5,4,5,5]]]
        d,p=f.diagnose(c,b,b+[lot(10),lot(11,family=1)])
        self.assertEqual(d['missing'],[0,1,0,0])
        self.assertFalse(d['ten_locked'])
        self.assertEqual(len(p),2)
        with self.assertRaises(ValueError):f.index(c[::-1],1)

    def test_conflicting_peaks(self):
        b=[lot(i) for i in range(8)]
        c=[['301/1000',[4,5,5,5]],['9/20',[5,4,5,5]]]
        d,p=f.diagnose(c,b,b+[lot(8,family=1),lot(9),lot(10,wear=95)])
        self.assertEqual((d['b_pairs'],d['peak_separately'],d['missing_total']),(2,[5]*4,1))
        self.assertEqual(d['first'],[4,5,5,5])

    def test_duplicate_or_two_bases(self):
        b=[lot(i) for i in range(8)]
        a=lot(9,base=True,family=1)
        c=lot(10,family=1)
        c.bucket=a.bucket
        d,p=f.diagnose([['301/1000',[4,5,5,5]]],b,b+[a,c])
        self.assertEqual(d['status'],'no_material_pair')
        self.assertFalse(f.diagnose([['301/1000',[4,5,5,5]]],b,b+[a,lot(11,base=True)])[1])

    def test_replaced_not_retained(self):
        r=rows()
        r[4]['by']=None
        left,_=screen(r)
        r[4]=rows()[4]
        r[0]['id']=89
        r[1]['price']-=1
        r[2]['amount']=3
        right,_=screen(r)
        self.assertEqual(f.curve(right,left)[0][1:],[[5]*4,[1,5,5,5]])
        self.assertTrue(f.probe_needed(f.curve(left)))
        self.assertFalse(f.probe_needed(f.curve(right)))

    def test_direct_enumeration(self):
        rng=random.Random(331)
        for _ in range(160):
            r=rows()
            for row in r:
                if rng.random()<.13:row['by']=None
                if rng.random()<.2:row['filters']={'float_max':rng.randrange(22,40)/100}
            page,_=screen(r)
            b=[lot(i,wear=rng.randrange(38,50),family=i%2) for i in range(8)]
            extras=[lot(i,rng.randrange(1,5000),rng.randrange(38,101),i%2,rng.random()<.4)
                    for i in range(8,15)]
            d,p=f.diagnose(f.curve(page),b,b+extras)
            options=[]
            for a,z in combinations(extras,2):
                if a.base and z.base:continue
                x=sum(w.wear for w in [*b,a,z])/10
                if not f.focuswear.BASE[0]<=x<f.focuswear.BASE[1]:continue
                counts=[len({u for i,u,(l,h),*_ in page.values() if i==j and l<=x<h})
                        for j in range(4)]
                gap=[max(0,5-n) for n in counts]
                options.append((sum(gap),max(gap),a.cost+z.cost,[a.key,z.key],counts))
            self.assertEqual(d['b_pairs'],len(options))
            if not options:continue
            best=min(options)
            self.assertEqual(d['missing_total'],best[0])
            if best[0]:
                self.assertEqual([t.key for t in p],best[3])
                self.assertEqual(d['first'],best[4])
            else:self.assertFalse(p)
