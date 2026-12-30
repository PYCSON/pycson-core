"""Compare family bounds with exhaustive synthetic ten-item portfolios."""
import unittest,json,zlib
from itertools import combinations
from fractions import Fraction as F
from random import Random
from test_focuswear import rows,screen
import focusrange as fr,focuswear as fw,focusbook as book,focusgroups as groups,join


def lot(i,w):
    return dict(name=book.INPUTS[i],wear=w,price=3700,mills=3700,
                paint=18,seed=52,delivery='regular')


class Bounds(unittest.TestCase):
    def test_exhaustive(self):
        rng=Random(618)
        for i in range(24):
            pool=[lot(0,rng.randrange(150,380)/1000) for _ in range(4+i%5)]
            while len(pool)<12:
                pool.append(lot(1,rng.randrange(380,450)/1000) if rng.randrange(2)
                            else lot(2,rng.randrange(450,999)/1000))
            pool.append(dict(pool[0],wear=pool[0]['wear']+1e-12))
            found={}
            names={r['name']:r['name'] for r in pool}
            shapes=[join.shape([r['name'],0,0,r['wear'],18,52,'regular'],names) for r in pool]
            for items in combinations(shapes,10):
                if len({x[2:] for x in items})!=10:continue
                g=sum(x[0]==0 for x in items)
                if 0<g<10:found.setdefault(g,[]).append(sum(x[1] for x in items)/10)
            self.assertEqual(fr.live(pool),[(g,min(xs),max(xs)) for g,xs in sorted(found.items())])

    def test_upper_endpoint(self):
        window=[(5,F('.4'),F('.45'))]
        self.assertFalse(fr.intersects(window,F('.3'),F('.4')))
        self.assertTrue(fr.intersects(window,F('.45'),F('.48')))
        self.assertTrue(fr.intersects([(3,F('.4'),F('.4'))],F('.4'),F('.5')))

    def test_no_inventory_proof(self):
        a=[lot(0,.16+i*.001) for i in range(10)]
        self.assertFalse(fr.live(a))
        self.assertFalse(fr.live(a[:8]+[lot(1,.40)]*3))
        self.assertFalse(fr.live(a[:8]+[lot(1,.40),dict(lot(1,.41),delivery='hold')]))

    def test_disjoint_mixes(self):
        # A single min/max across all mixes would wrongly overlap the bid.
        pool=[lot(0,.28+i*.00001) for i in range(8)]+[lot(1,.4+i*.00001) for i in range(8)]
        ranges=fr.live(pool)
        a=rows()
        a[-1]['filters']=dict(float_min=.236,float_max=.239)
        left,_=screen(a)
        info=fw.sweep(left,{},ranges=ranges)
        self.assertTrue(info['bands'])
        self.assertEqual(info['material_gap']['closest'],[5,5,5,4])
        self.assertNotIn('material_gap',fw.sweep(left,{},ranges=[(2,F('.46'),F('.64'))]))

    def test_replay(self):
        pool=[lot(0,.16+i*.00001) for i in range(6)]+[lot(1,.40+i*.00001) for i in range(6)]
        names=dict(enumerate(book.INPUTS,1))
        frame=[None]*5+[12,zlib.compress(json.dumps(dict(rows=[
            [1+i//6,f'{i+1:032x}',3700,r['wear'],18,52,'regular']
            for i,r in enumerate(pool)])).encode())]
        a=rows()
        a[-1]['filters']=dict(float_min=.22)
        data=fw.sweep(screen(a)[0],{},ranges=fr.live(pool))
        gap=data['material_gap']
        fr.verify(gap,data,frame,names)
        with self.assertRaises(ValueError):fr.verify(dict(gap,ranges=[]),data,frame,names)
        with self.assertRaises(ValueError):fr.verify(gap,dict(data,bands=[dict(lo='.39',hi='.41')]),frame,names)
        with self.assertRaises(ValueError):fr.verify(dict(gap,closest=[5]*4),data,frame,names)
        stats=[dict(public=n,accounts=d) for n,d in zip([85,5,5,5],[5,5,5,4])]
        self.assertIsNone(groups.split(stats,fw.sweep(screen(a)[0],{})))
        self.assertEqual(groups.split(stats,data),[[3],[0,1,2]])
