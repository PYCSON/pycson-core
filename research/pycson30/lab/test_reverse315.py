"""Adversarial synthetic reports, no API access."""
from copy import deepcopy
from itertools import combinations
import math
import unittest
import reverse315 as rv
from test_independent import sample


def fixture():
    p=rv.ROUTES['fowl']
    rows=[]
    for title,(g,a,b) in p['inputs'].items():
        for j in range(rv.FILL.get(g,0)):
            rows.append([title,'W',a+(b-a)*(.25+j*.0001),4.])
    return dict(format='check315',kind='double',code='fowl',rows=rows,extra=0.,
                reason='checked',started='2026-12-26T10:00:00+08:00',pass_seconds=[0.,7.,32.,45.],
                elapsed=50.,market_calls=0,book={t:[60.,59.,58.] for t in p['outputs']},
                known={t:[] for t in p['outputs']})


class Reverse(unittest.TestCase):
    def test_zero_reweights(self):
        d=fixture()
        # No orders, no materials for the removed family.
        for t,(g,*_) in rv.ROUTES['fowl']['outputs'].items():
            if g=='Breakout':
                d['book'][t]=[]
        r=rv.observation(d)
        self.assertIsNone(r['original'])
        self.assertEqual(r['best_third']['mix'],rv.FILL)
        self.assertAlmostEqual(r['six_three_one']['net'][2],58*rv.C.sell-rv.C.cost([40]))
        self.assertIsNone(r['best_third']['net'][3])
        self.assertFalse(r['eligible_for_review'])
        d['known']=deepcopy(d['book'])
        self.assertTrue(rv.observation(d)['eligible_for_review'])

    def test_no_filling_missing_quotes(self):
        d=fixture()
        title=next(t for t,(g,*_) in rv.ROUTES['fowl']['outputs'].items() if g=='Glove')
        d['book'][title].pop()
        self.assertIsNone(rv.observation(d)['best_third'])
        d['known'][title]=[80.]
        with self.assertRaises(ValueError):
            rv.observation(d)

    def test_only_fresh_files(self):
        for k,v in [('kind','archive'),('kind','prefilter'),('kind','exits'),('reason','unfilled'),
                    ('pass_seconds',[0,1,4,6]), ('market_calls',1), ('extra',math.inf)]:
            with self.assertRaises(ValueError):
                rv.observation(dict(fixture(),**{k:v}))

    def test_sites_share_stock(self):
        d=fixture()
        d['market_calls']=2
        a=d['rows'].pop()
        d['rows'] += [[t,'Market',w,p] for t,_,w,p in d['rows']]
        self.assertIsNone(rv.observation(d)['best_third'])
        d['rows'].pop()  # One unit exists only on W and another only on Market.
        d['rows'].append([a[0],'Market',a[2],1.])
        d['extra']=1.25
        r=rv.observation(d)['best_third']
        self.assertEqual(r['venue'],'mixed')
        self.assertAlmostEqual(r['cost'],rv.C.cost([32.,5.])+1.25)

    def test_distinct_and_extra(self):
        d=fixture()
        d['known']={t:[20.,19.,18.] for t in d['book']}
        r=rv.observation(d)
        self.assertTrue(r['guarded']['net'][2]>0)
        self.assertFalse(r['eligible_for_review'])
        d['extra']=3.
        self.assertAlmostEqual(rv.observation(d)['guarded']['net'][2],r['guarded']['net'][2]-3.)

    def test_concentration_on_identical_mix(self):
        d=fixture()
        d['known']=deepcopy(d['book'])
        title=next(t for t,(g,*_) in rv.ROUTES['fowl']['outputs'].items() if g=='Glove')
        d['book'][title]=[200.,200.,200.]
        r=rv.observation(d)
        self.assertGreater(r['distinct_guarded']['headline_peak'],.45)
        self.assertFalse(r['eligible_for_review'])

    def test_conflict_search(self):
        # Brute-force comparison with routes sharing a lucrative component.
        choices=[('AB',12.), ('AC',11.), ('BD',10.), ('CD',2.), ('D',4.)]
        def opt(allowed):
            return max((dict(mix=dict.fromkeys(g,1),score=v) for g,v in choices if set(g)<=allowed),
                       key=lambda r:r['score'],default=None)
        best,work=rv.pair('ABCD',opt)
        self.assertFalse(best[0]['mix'].keys() & best[1]['mix'].keys())
        self.assertEqual(min(r['score'] for r in best),
                         max(min(s,t) for (a,s),(b,t) in combinations(choices,2) if set(a).isdisjoint(b)))
        self.assertLessEqual(work,16)
        self.assertIsNone(rv.pair('AB',opt)[0])

    def test_cut_goal(self):
        offers,x,q=sample()
        rows=[rv.L.ro.Row(r.group,r.key,2.,r.wear) for r in offers]
        # Flat identical returns, each of the ten prices fixed.
        q={k:[22.,21.,19.8] for k in q}
        gap=rv.C.cost([20])-rv.C.sell*19.8
        for target in (-1.,0.):
            t=rv.ind.solve_cut((rows,x,q),2,False,goal=target)
            self.assertAlmostEqual(t['fraction'],(gap+target)/(4*rv.C.buy))
        self.assertIsNone(rv.ind.solve_cut((rows,x,q),1,False,.02,goal=-1))

    def test_budget(self):
        r=rv.observation(dict(fixture(),extra=1.5))['six_three_one']
        self.assertAlmostEqual(r['third_return']-rv.C.cost([r['single_site_goal']])-1.5,-1.)
        self.assertAlmostEqual(r['third_return']-rv.C.cost([r['single_site_even']])-1.5,0.)


if __name__=='__main__':
    unittest.main()
