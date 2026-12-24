"""Small enough to enumerate without the production solver. No live data."""
from collections import Counter
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile
import json
import math
import random
import unittest

import reviewloop as r
import reviewdepth as rd

cs = r.cs


def fixture(n=6, q=15.):
    rows={g:[(1.,math.inf,.20+i/1000,g) for i in range(n)] for g in 'AB'}
    ex={g:[(g,0.,1.)] for g in rows}
    bids={g+' (Field-Tested)':[q,q-.1,q-.2] for g in rows}
    return rows,ex,bids


def controls():
    rng=random.Random(353)
    stats=Counter()
    for case in range(48):
        prices=[rng.uniform(.70,1.70) for _ in range(13)]
        items=[cs.l.ro.Row('ABC'[i%3],('ABC'[i%3],i),p,rng.uniform(.16,.37))
               for i,p in enumerate(prices)]
        ex={g:[(g+'a',0.,1.),(g+'b',0.,1.)] for g in 'ABC'}
        q=rng.uniform(5.,22.)
        bids={g+i+' (Field-Tested)':[v+2,v+1,v]
              for g in 'ABC' for i in 'ab' for v in [q+rng.random()]}
        count=case%3
        cut=.2 if count else 0.
        def value(pick):
            amounts=sorted((x.price for x in pick),reverse=True)
            pay=sum(amounts)-cut*sum(amounts[:count])
            # Direct, single-site cash formula; no solver helper or bound.
            gross=sum(bids[x.group+i+' (Field-Tested)'][2] for x in pick for i in 'ab')/20
            return (gross*.98*.985-1.)*.99-(1.039*pay+.35)*(1+.05*14/365)
        optimum=max(value(pick) for pick in combinations(items,10))
        res=rd.evaluate(items,ex,bids,count,cut)
        if res['cap'] is None or res['cap']<optimum-1e-6:
            raise AssertionError('cap below enumeration')
        if res['checked']:
            if res['score'] is None or abs(res['score']-optimum)>2e-6:
                raise AssertionError('integer mismatch')
        elif optimum>=0:
            raise AssertionError('missed profitable pick')
        if optimum>0 and (res['action'].startswith('stop') or res['action']=='review_data'):
            raise AssertionError('positive dismissed')
        stats['positive' if optimum>0 else 'negative']+=1
        stats['solved' if res['checked'] else 'skipped']+=1
    return dict(stats)


class Loop(unittest.TestCase):
    def test_positive_and_negative_controls(self):
        v=controls()
        self.assertGreater(min(v['positive'],v['negative'],v['skipped']),5)

    def test_gates_are_distinct(self):
        for scenario,label in [([.5,None,None],'watch_below_target'),
            ([1.,None,None],'missing_depth'),([2,1.,0.],'stop_for_these_prices'),
            ([2,1,.01],'review_costs_risk_and_delivery'),([3,.99,.1],'watch_below_target'),
            ([None,None,None],'review_data'),([2,None,.1],'review_data'),
            ([3,2,math.nan],'review_data'),([2,1,2],'review_data')]:
            self.assertEqual(r.gate(scenario),label)
        self.assertEqual(r.gate([2,1,.01],limits=True,confirmed=True),'independent_review_only')

    def test_top_bid_never_creates_depth(self):
        rows,ex,b=fixture()
        z=r.tier(rows,ex,b)
        self.assertEqual(z['action'],'missing_depth')
        self.assertEqual(z['witness']['ranks'][1:],[None,None])
        self.assertEqual(r.tier(*fixture(q=12.7))['action'],'watch_below_target')
        self.assertEqual(r.tier(*fixture(q=11.))['action'],'stop_for_these_prices')

    def test_risk_gate_and_no_fake_orders(self):
        rows,ex,b=fixture(q=21.)
        items=[cs.l.ro.Row(g,(g,i),p,w) for g in 'AB' for i,(p,_,w,_) in enumerate(rows[g])]
        for g in 'AB':
            ex[g].append((g+'2',0.,1.))
            b[g+'2 (Field-Tested)']=[20,19,18]
        self.assertEqual(rd.evaluate(items,ex,b,strict=True)['action'],'review_costs_risk_and_delivery')
        self.assertEqual(rd.evaluate(items,ex,b,1,.2,True)['action'],'simulated_only')
        b['A (Field-Tested)'].pop()
        self.assertEqual(rd.evaluate(items,ex,b)['action'],'no_covered_band')
        b['A (Field-Tested)']=[1,2,3]
        self.assertRaises(ValueError,rd.evaluate,items,ex,b)

    def test_two_venues_do_not_get_one_fee(self):
        rows,ex,b=fixture(n=5,q=13.6)
        rows['B']=[(math.inf,1.,w,k) for _,_,w,k in rows['B']]
        z=r.tier(rows,ex,b)
        self.assertAlmostEqual(z['first_upper']-z['witness']['cash'],cs.CARD.site,places=4)
        self.assertEqual(z['action'],'refine_venue_cost')

    def test_disjoint_batches_and_unresolved_tail(self):
        rows,ex,b=fixture(n=10)
        source=dict(cs.prices(rows,'W'))
        wins=list(cs.envelopes(source,ex,b,r.BASIS))
        self.assertIsNone(r.compact(source,wins,1))
        caps=r.compact(source,wins+wins)
        self.assertEqual(len(caps),2)
        for n,v in enumerate(caps,1):
            self.assertAlmostEqual(v,n*(15.*r.BASIS.sell-10*r.BASIS.buy-1),places=4)

    def test_bound_on_distinct_wear_bands(self):
        rng=random.Random(353)
        for _ in range(12):
            rows,ex,b=fixture(n=10)
            for g in rows:
                rows[g]=[(rng.uniform(.8,1.1),math.inf,(.22 if i<5 else .41)+rng.uniform(-.005,.005),g)
                         for i in range(10)]
                b[g+' (Well-Worn)']=[rng.uniform(14.,16.)]
            source=dict(cs.prices(rows,'W'))
            wins=list(cs.envelopes(source,ex,b,r.BASIS))
            caps=r.compact(source,wins)
            gross=sum(v[0] for v in b.values())/2
            paid=sum(x[0] for group in rows.values() for x in group)
            self.assertGreaterEqual(caps[1],gross*r.BASIS.sell-paid*r.BASIS.buy-2.)

    def test_reject_corrupt_witness(self):
        rows,ex,b=fixture()
        keys=[(g,i) for g in 'AB' for i in range(5)]
        self.assertRaises(ValueError,r.check_pick,{},keys[:-1]+[keys[0]],rows,ex,b)
        pick=dict(mix={'A':5,'B':5},paid={'W':10.},top_gross=17.,mean=.202,relaxed=3.)
        self.assertRaises(ArithmeticError,r.check_pick,pick,keys,rows,ex,b)

    def test_solver_timeout_does_not_become_no_edge(self):
        with patch.object(cs,'milp',return_value=SimpleNamespace(status=1)):
            self.assertRaises(ArithmeticError,r.tier,*fixture())
        self.assertRaises(ValueError,r.decide,{})
        self.assertRaises(ValueError,r.tier,{}, {}, {})

    def test_cache_data_binding(self):
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)
            def save(changed,book):
                with ZipFile(folder/'PYCSON_313_replay.zip','w') as z:
                    stem='PYCSON_313_replay/'
                    z.writestr(stem+'app/schema.json','[]')
                    z.writestr(stem+'lab/pair312D.gz',book)
                    for g in r.GROUPS:
                        z.writestr(stem+'lab/D312_'+g+'.gz',str(g==changed))
            save(None,'b1')
            old=r.binding(folder,'D')
            save('Res_ST','b1')
            new=r.binding(folder,'D')
            self.assertEqual([g for g in r.GROUPS if new[g]!=old[g]],['Res_ST'])
            save('Res_ST','b2')
            other=r.binding(folder,'D')
            self.assertTrue(all(new[g]!=other[g] for g in r.GROUPS))
            with patch.object(r,'FEE',1.5):
                self.assertNotEqual(other,r.binding(folder,'D'))

    def test_same_input_zero_work_and_corruption_recovery(self):
        with TemporaryDirectory() as tmp, patch.object(r,'binding',return_value={g:g for g in r.GROUPS}), \
             patch.object(cs,'load',return_value=fixture(q=10.)) as loader:
            here=Path(tmp)
            self.assertEqual(r.run(here,'D',here)['cache_hits'],0)
            loader.reset_mock()
            self.assertEqual(r.run(here,'D',here)['cache_hits'],8)
            loader.assert_not_called()
            p=here/'Res_ST.json'
            x=json.loads(p.read_bytes())
            x['row']['first_upper']=1000
            r.write_json(p,x)
            self.assertEqual(r.run(here,'D',here)['cache_hits'],7)
            loader.assert_called_once_with(here,'D','Res_ST')

    def test_mutation_cannot_publish_stale_state(self):
        with TemporaryDirectory() as tmp, patch.object(r,'binding',side_effect=[{g:g for g in r.GROUPS},{}]), \
             patch.object(cs,'load',return_value=fixture(q=10.)):
            self.assertRaises(RuntimeError,r.run,Path(tmp),'D',Path(tmp))
            self.assertEqual(list(Path(tmp).iterdir()),[])

    def test_reference_failures_are_blocking(self):
        import reviewcheck
        old={'pooled_D_necessary_only':{g:dict(pooled_bound=dict(windows=2,verify=0,candidates=[]))
                                       for g in r.GROUPS},
             'batch_limit':dict(action='stop_under_model'),'audit':dict(actual={'demo':[dict(card_reference=-1)]})}
        panel=dict(panel='D',tiers={g:dict(windows=2,over_one=0,first_upper=-.2) for g in r.GROUPS},
                   batch=dict(verdict=dict(action='stop_under_model')))
        a={k:dict(action='stop_by_bound',cap=-.1,checked=False,score=None) for k in reviewcheck.SCENARIOS}
        b={k:dict(action='stop_by_bound',cap=-.1,checked=True,score=-1) for k in reviewcheck.SCENARIOS}
        a['series']=b['series']='demo'
        reviewcheck.validate(panel,[a],old,[b])
        b['two20']['score']=.10
        self.assertRaises(ArithmeticError,reviewcheck.validate,panel,[a],old,[b])
        self.assertRaises(ArithmeticError,reviewcheck.validate,panel,[],old)
        panel['tiers'][r.GROUPS[0]]['windows']=1
        self.assertRaises(ArithmeticError,reviewcheck.validate,panel,[a],old)

    def test_compact_inconclusive_uses_detail_solver(self):
        row={'first_upper':-1., 'action':'stop_for_these_prices','upper_excess':None,'windows':1}
        with patch.object(r,'binding',return_value={g:g for g in r.GROUPS}), \
             patch.object(cs,'load',return_value=fixture()), \
             patch.object(r,'tier',side_effect=lambda *a:dict(row)), \
             patch.object(r.batch,'audit',return_value={'upper_excess':.25}) as fallback:
            z=r.run(Path('.'))
            self.assertEqual(fallback.call_count,len(r.GROUPS))
            self.assertEqual(z['batch']['verdict']['action'],'needs_disjoint_witness')

    def test_filter_preserves_prices_and_rejects_truncated_panel(self):
        import gzip
        with TemporaryDirectory() as d:
            folder=Path(d)
            stem='PYCSON_313_replay/'
            def make(n):
                with ZipFile(folder/'PYCSON_313_replay.zip','w') as z:
                    schema=[['Res','The Demo Collection',[['x',0,100]],[['y',0,100]]]]
                    z.writestr(stem+'app/schema.json',json.dumps(schema))
                    info={'top':{'y':15700},'groups':{'Res_Normal':{'assets':n}}}
                    z.writestr(stem+'lab/pair312D.gz',gzip.compress(json.dumps(info).encode()))
                    data=b'1\tx (Field-Tested)\t.22\t1010\t850\t99\n2\tx (Field-Tested)\t.22\t900\t800\t70\n'
                    z.writestr(stem+'lab/D312_Res_Normal.gz',gzip.compress(data))
            make(2)
            rows,_,_=cs.load(folder,'D','Res_Normal')
            self.assertEqual(len(rows['Demo']),1)
            self.assertEqual(rows['Demo'][0][:2],[.9,.85])
            make(3)
            self.assertRaises(ValueError,cs.load,folder,'D','Res_Normal')
