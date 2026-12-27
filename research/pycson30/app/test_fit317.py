"""The oracle reconstructs output wear directly for every ten-subset."""
from collections import Counter
from itertools import combinations
import json
from pathlib import Path
import random
import tempfile
import unittest

import feed317
import fit317 as f
import panel316
import study316 as study
from test_study316 import append, frame


def oracle(rows,book,spec):
    items = [f.e.item(spec,row) for row in rows]
    lead = {}
    for xs in combinations(items,10):
        mean = sum(x.norm for x in xs)/f.SCALE
        mix = Counter(spec['inputs'][x.skin][0] for x in xs)
        if len(mix)<2:
            continue
        weights = {}
        for n,(g,l,h,k) in spec['outputs'].items():
            if g not in mix or len(book.get(n,()))<5:
                continue
            w = mean*(h-l)+l
            lo,hi = f.e.target.EDGES[k:k+2]
            if lo+(.0005 if k else 0)<=w<hi-(.0005 if k<4 else 0):
                weights[n]=mix[g]/20
        if len(weights)!=2*len(mix):
            continue
        paid=(sum(x.price for x in xs)*1.039/1000+.35)*(1+.05*14/365)
        rev={t:[(.955647*x-.99)*.99 for x in book[t][2:5]] for t in weights}
        cash=[sum(w*rev[t][k] for t,w in weights.items()) for k in range(3)]
        if any(line[1]<12 or weights[t]*line[0]>.45*(cash[1]+weights[t]*(line[0]-line[1]))+1e-10
               for t,line in rev.items()):
            continue
        margin=min(cash[0]-1,cash[1]-2e-7,cash[2])-paid
        for k,val in [('best',margin),('best3',cash[1]-paid),('g55',margin)]:
            if k=='g55' and mix!=f.old.G55:
                continue
            lead[k]=max(lead.get(k,-1e9),val)
    return lead


class TestReverse(unittest.TestCase):
    def test_catalog(self):
        for side in f.ST:
            self.assertEqual(len(f.ST[side]),len(f.NORMAL[side]))
            self.assertTrue(feed317.PROFILE[side].items()<=f.ST[side].items())
        self.assertEqual(len(f.ST['outputs']),128)
        self.assertEqual(len(f.ST['inputs']),187)

    def test_oracle(self):
        rng=random.Random(762)
        for st in (True,False):
            spec=f.ST if st else f.NORMAL
            for i in range(8):
                rows=[]
                for j in range(14):
                    g=rng.choice(['CS20','Gallery'] if i==0 else
                        ['CS20','Gallery','Revolution','Recoil','Prisma','Danger Zone'])
                    w=rng.uniform(.06,.86)
                    for title,(group,l,h) in spec['inputs'].items():
                        k=f.e.target.GRADES.index(title.rsplit(' (',1)[1][:-1])
                        a,b=f.e.target.EDGES[k:k+2]
                        if group==g and a<=l+(h-l)*w<b:
                            rows.append([title,'W',l+(h-l)*w,rng.randint(2200,10000)/1000])
                            break
                book={t:sorted([rng.randint(21,100)for _ in range(5)],reverse=True)
                      for t in spec['outputs'] if rng.random()>.05}
                actual=f.solve(rows,book,st=st)
                target=oracle(rows,book,spec)
                for k in f.OPTIONS:
                    self.assertEqual(actual[k] is not None,k in target)
                    if k in target:self.assertAlmostEqual(
                        actual[k]['net'][1] if k=='best3' else actual[k]['margin'],target[k])

    def test_switch_grade_cannot_confirm(self):
        s=frame()
        plan,state=study.evaluate(s,model=f)
        self.assertTrue(plan['screen_pass'])
        follow=frame(1)
        n=next(t for t in follow['book'] if 'Vaporwave' in t)
        follow['book'][n.replace('Field-Tested','Minimal Wear')]=follow['book'].pop(n)
        z,_=study.evaluate(follow,state,model=f)
        self.assertFalse(z['confirmed'] or z['plans'])
        self.assertEqual(z['follow'],'exit_unavailable')

    def test_genuine_new_wear_band(self):
        # The old fixed FT Vaporwave cannot be used for this mean.
        names=[('UMP-45 | Neo-Noir (Well-Worn)',4,.39),
               ('Dual Berettas | Melondrama (Minimal Wear)',6,.13)]
        rows=[[f.e.ST+n,'W',w+i*.0001,4.]for n,count,w in names for i in range(count)]
        cash={n:[55.]*5 for n in feed317.OUTPUTS}
        result=f.solve(rows,cash)['best']
        vap=next(n for n in result['outputs']['Gallery'] if 'Vaporwave' in n)
        self.assertIn('(Minimal Wear)',vap)
        self.assertTrue(study.verify(result,cash,cash,f.ST)['distinct_pass'])
        cash[vap]=[55.]*4
        self.assertFalse(f.solve(rows,cash)['best'])

    def test_store_and_follow(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)
            db=study.j.Journal(path,True,60)
            try:
                for t in (100,160,220):append(db,t)
                old=study.Replay(path).step()[0]
                latest=study.Replay(path,f).step()[0]
                self.assertEqual(latest['counters']['buyer_confirmed'],1)
                self.assertEqual(old['best']['best']['net'],latest['best']['best']['net'])
                self.assertIn('review317.json',panel316.display(latest,False,True)[1])
                raw=(path/'Reports'/'review317.json').read_text('utf8')
                self.assertEqual(json.loads(raw),latest)
                self.assertNotIn('local-',raw)
                self.assertNotIn('locked',raw)
                self.assertNotIn('items',raw)
            finally:
                db.close()

    def test_repair_keeps_eight_and_is_not_confirmed(self):
        first,state=study.evaluate(frame(),model=f)
        for missing in ([0],[0,1],[1,7]):
            b=frame(1)
            for i in missing:
                b['rows'][i][2]+=.001
                b['keys'][i]+='other'
            b['known']={}
            obs,_=study.evaluate(b,state,f)
            alt=obs['repair']
            self.assertEqual(alt['replace'],len(missing))
            self.assertEqual(alt['price'],4*len(missing))
            self.assertFalse(alt['distinct_pass'] or obs['confirmed'])
            self.assertEqual(alt['net'],first['plans']['best']['net'])
            self.assertGreater(alt['margin'],0.)
            for k,limit in [('joint_cap',alt['margin']),('third_cap',alt['net'][1]-2*f.e.EPS)]:
                mills=round((40-alt['price']+alt[k])*1000)
                self.assertLessEqual(f.old._bill(mills),alt['cost']+limit+1e-10)
                self.assertGreater(f.old._bill(mills+1),alt['cost']+limit)
            self.assertNotIn('repair',study.evaluate(dict(b,gap=True),state,f)[0])
            obs,_=study.evaluate(dict(b,book={}),state,f)
            self.assertEqual(obs['repair']['status'],'depth')

    def test_duplicate_is_not_repair(self):
        _,state=study.evaluate(frame(),model=f)
        b=frame(1)
        b['keys'][1]='unrelated'
        obs,_=study.evaluate(b,state,f)
        self.assertEqual(obs['repair']['status'],'no_fit')
        self.assertFalse(obs['confirmed'])

    def test_pair_heap_matches_exhaustive(self):
        rng=random.Random(973)
        for _ in range(100):
            deck=f.e.merge([f.e.Item('x','W',i,rng.randrange(1,60),rng.randrange(80)) for i in range(21)])
            lo=rng.randrange(156)
            hi=lo+rng.randrange(1,12)
            target=min((a.price+b.price for a,b in combinations(deck,2)
                        if lo<=a.norm+b.norm<hi),default=None)
            alt=f.fill(['a','a'],{'a':deck},lo,hi)
            self.assertEqual(target,sum(x.price for x in alt) if alt else None)
            if alt:self.assertNotEqual(alt[0].key,alt[1].key)

    def test_dynamic_anchor_caps(self):
        depth={n:[58.,56.,54.,52.,50.] for n in feed317.OUTPUTS}
        for key,(nu,na,targets) in f.WATCH.items():
            asks=[[n,'W',w+i*.0001,4.] for n,w,count in
                 [(f.BASE_AUG,.21,na),(f.BASE_UMP,.53 if nu==5 else .47,nu)]
                 for i in range(count)]
            targetwear=[.16] if key=='xiang' else [.395,.46]
            asks+=[[n,'W',w,8.] for w,n in zip(targetwear,targets)]
            self.assertLessEqual({x[0]for x in asks},set(feed317.INPUTS))
            actual=f.solve(asks,depth)['watch'][key]
            self.assertEqual(actual['status'],'fit')
            self.assertEqual(actual['price'],8*len(targets))
            self.assertEqual(actual['fixed'],4*(nu+na))
            self.assertLess(actual['stress_cap'],actual['joint_cap'])
            self.assertLess(actual['joint_cap'],actual['third_cap'])
            self.assertEqual(f.solve(asks[:-1],depth)['watch'][key]['status'],'supply')
            self.assertEqual(f.solve(asks,{})['watch'][key]['status'],'depth')
            asks[0][3]+=.2
            self.assertAlmostEqual(f.solve(asks,depth)['watch'][key]['joint_cap'],
                                   actual['joint_cap']-.2)
            asks[-1][2]=.36 if key=='xiang' else .74
            self.assertEqual(f.solve(asks,depth)['watch'][key]['status'],'wear')

    def test_no_partial_or_double_use(self):
        x=frame()
        with self.assertRaises(f.e.Budget):f.solve(x['rows'],x['book'],limit=0)
        self.assertIsNone(f.solve(x['rows'][:-1]+x['rows'][:1],x['book'])['best'])
        with self.assertRaises(KeyError):
            f.solve(x['rows'],x['book'],st=False)


if __name__=='__main__':
    unittest.main()
