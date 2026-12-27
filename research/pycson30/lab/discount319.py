"""Independent binary optimization on a single archived Waxpeer snapshot.
Rows are never cloned. Free is an optimistic bound. For each cap the two
discounted slots can be repriced, not replaced by hypothetical wear.
"""
import os
os.environ.setdefault("OPENBLAS_NUM_THREADS","1")
from collections import Counter
from itertools import combinations
from pathlib import Path
import json,sys
import numpy as np
from scipy.optimize import milp,Bounds,LinearConstraint
from scipy.sparse import eye,hstack,csr_matrix
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent/'app'))
import fit317 as f
import pulse319 as live
import study316 as study
e=f.e


def benchmark(data):
    """Compare the old locked-ten replay to forcing every withheld subset."""
    pool=e.merge(e.item(f.ST,r) for r in data['rows'])
    keys=list(map(str,range(len(pool))))
    current=dict(zip(keys,pool))
    book=data['book']
    lead=f.solve([x.export() for x in pool],book)['best']
    winners=[keys[pool.index(e.item(f.ST,r))] for r in lead['items']]
    results=[]
    for full in (False,True):
        for count in (1,2):
            gain=[]
            for held in combinations(winners,count):
                keep=[k for k in (keys if full else winners) if k not in held]
                frame=dict(sid=1,seq=2,end_ms=1,keys=keep,rows=[current[k].export() for k in keep],
                           book=book,known={},gap=False)
                _,state=study.evaluate(frame,None,live)
                live.remember(state,frame)
                old=state['result']['best']
                events=[(1000+1000*i,'new',k,current[k]) for i,k in enumerate(held)]
                args=state,frame,events,5000,current
                if old:
                    old=live.prev.replay(*args).get('peak',old)
                new=live.replay(*args)
                assert new['status']=='ok'
                final=new.get('peak') or state['result']['best']
                assert abs(final['margin']-lead['margin'])<1e-6
                gain.append(final['margin']-old['margin'] if old else None)
            results.append(dict(full_pool=full,held=count,recovered=len(gain),
                                missing_prior=sum(v is None for v in gain),
                                improved=sum(v is not None and v>1e-6 for v in gain),
                                max_gain=max((v for v in gain if v is not None),default=None)))
    return results


def experiment(data):
    pool=e.merge(e.item(f.ST,row)for row in data['rows'])
    assert all(x.site=="W" for x in pool) and len(pool)>=10 and sum(x.price for x in pool[:8])>=5000
    cash=f.proceeds(f.ST,data['book'])
    group=lambda x:f.ST['inputs'][x.skin][0]
    regions=list(f.zones(f.ST,cash,set(map(group,pool))))
    # Cover all candidate intersections by allowing each line to be absent.
    # A feasible mix's largest lower wear bound is necessarily in this set.
    edges=sorted({v for region in regions for a,b,_ in region.values() for v in [a,b]})
    tiles=[]
    for l,h in zip(edges,edges[1:]):
        bands={g:n for reg in regions for g,(a,b,n)in reg.items()if a<=l and b>=h}
        if len(bands)>1:tiles.append((l,h,bands))

    def optimize(tile,k,criterion,rate):
        low,high,bands=tile
        rows=[x for x in pool if group(x)in bands]
        n=len(rows)
        # x selects ordinary items, y selects discounted items, z is the margin.
        A=[];L=[];H=[]
        def add(a,lo=-np.inf,hi=np.inf,z=0):
            A.append(np.r_[a,z]);L.append(lo);H.append(hi)
        def twice(a):return np.r_[a,a]
        ones=np.ones(n)
        add(twice(ones),10,10)
        add(np.r_[ones*0,ones],k,k)
        add(twice([x.norm/e.UNIT*1000 for x in rows]),low/e.UNIT*1000,high/e.UNIT*1000)
        for g in bands:
            add(twice([float(group(x)==g) for x in rows]),hi=9)
        income=[twice([sum(cash[nm][j]for nm in bands[group(x)])/20 for x in rows])for j in range(3)]
        for g,titles in bands.items():
            weight=twice([float(group(x)==g)/20 for x in rows])
            for t in titles:add((.55*cash[t][0]+.45*cash[t][1])*weight-.45*income[1],hi=1e-10)
        listed=np.array([x.price/1000 for x in rows])
        stress=1.01 if criterion=='stress' else 1.
        cost=np.r_[listed,rate*listed]*e.BUY*stress
        tests=[1]if criterion=='third' else [0,1,2]
        for j in tests:
            add(cost-income[j],hi=-e.SITE*stress-[1,2*e.EPS,0][j],z=1)
        G=hstack([eye(n),eye(n),csr_matrix((n,1))],format='csc')
        model=milp(np.r_[np.zeros(2*n),-1],integrality=np.r_[np.ones(2*n),0],bounds=Bounds(np.r_[np.zeros(2*n),-np.inf],np.r_[np.ones(2*n),np.inf]),constraints=[LinearConstraint(A,L,H),LinearConstraint(G,-np.inf,1)],options={'mip_rel_gap':0.0,'time_limit':12.0})
        if model.status==2:return None
        assert model.success and abs(model.fun-model.mip_dual_bound)<1e-6,model.message
        keep=[r for x,r in zip(model.x,rows)if x>.5]
        disc=[r for x,r in zip(model.x[n:],rows)if x>.5]
        total=keep+disc
        wear=sum(x.norm for x in total)
        assert len({x.key for x in total})==10 and len(disc)==k and low<=wear<high
        mix=dict(Counter(map(group,total)))
        names={g:bands[g]for g in mix}
        fixed=sum(x.price for x in keep)
        spec=sum(x.price for x in disc)
        bill=f.old._bill(fixed+spec*rate)
        base=f.recompute(mix,names,cash,0)
        res=f.recompute(mix,names,cash,bill)
        value=res['net'][1]-2*e.EPS if criterion=='third' else res['margin']-(stress-1.)*bill
        assert abs(value+model.fun)<1e-6
        caps=f.caps(fixed,base)
        cap=caps[criterion+'_cap']
        if k and cap is not None:assert cap<=spec/1000
        return dict(score=value,dual=-model.mip_dual_bound,net=res['net'],mix=mix,normalized_mean=wear/f.SCALE,faces8_or_9_or_10=fixed/1000,discounted_original=spec/1000,assumed_bill=bill,limit=cap if k else None,caps=caps if k else None,anchors=[x.export()for x in disc],regular=[x.export()for x in keep])
    def query(k,criterion,rate):
        results=[optimize(tile,k,criterion,rate)for tile in tiles]
        best=max((r for r in results if r),key=lambda r:r['score'])
        best['upper_by_tile']=[r and r['dual'] for r in results]

        return best
    out=dict(tests={})
    for k,rate in [(0,1.),(1,0.),(2,0.),(2,.8)]:
        for target in ['third','joint']+(['stress'] if k and rate==0 else []):
            tag=f'{k}_{int(rate*100)}_{target}'
            out['tests'][tag]=dict(query(k,target,rate),slots=k,paid_fraction=rate,objective=target)
    # Dinkelbach updates: for a fixed basket the margin is affine in the
    # remaining price fraction, with strictly negative slope. A global max at
    # zero margin certifies the minimum possible uniform discount.
    out['minimum_discount']={}
    for k in [1,2]:
        for objective in ['third','joint','stress']:
            ref=out['tests'][f'{k}_0_{objective}']
            rate=0.
            for _ in range(9):
                rate+=ref['score']/(e.BUY*ref['discounted_original']*(1.01 if objective=='stress' else 1.))
                ref=query(k,objective,rate)
                if abs(ref['score'])<1e-7:break
            assert abs(ref['score'])<1e-7 and max(x for x in ref['upper_by_tile'] if x is not None)<1e-7
            out['minimum_discount'][f'{k}_{objective}']=dict(continuous_discount=1.-rate,price_fraction=rate,witness=ref)
    # Verify each illustrated cap and the next mill in the app's independent
    # batch evaluator. Duplicate-free tickets keep all original wear values.
    pairs=[]
    for field in ('tests','minimum_discount'):
        for name,y in out[field].items():
            r=y.get('witness',y)
            slots=len(r['anchors'])
            if not slots or '80' in name:continue
            price=round(r['limit']*1000)
            for p in (price,price+1):
                arr=r['regular']+[[*a[:3],(p//slots+(i<p%slots))/1000]for i,a in enumerate(r['anchors'])]
                assert all(x[3]<=a[3] for x,a in zip(arr[-slots:],r['anchors']))
                z=f.solve(arr,data['book'])['best']
                hit=(z['net'][1]>=2e-7 if 'third'in name else z['margin']>=(.01 if 'stress'in name else 0)*z['cost'])
                assert hit==(p==price),(name,p)
            pairs.append(name)

    def compact(r):
        return dict(mix=r['mix'],net=r['net'],score=r['score'],original=r['discounted_original'],cap=r['limit'])
    return dict(rows=len(pool),eligible_books=len(cash),regions=len(tiles),brackets_verified=len(pairs),
                                                    hypothetical={name:compact(r) for name,r in out['tests'].items() if '80' not in name},
                                                    two_at_20pct_net=out['tests']['2_80_third']['net'],
                                                    min_uniform_discount={name:dict(fraction=r['continuous_discount'],**compact(r['witness']))
                                                                                                                                            for name,r in out['minimum_discount'].items()})


if __name__=='__main__':
    if not __debug__ or len(sys.argv)!=2:
        raise SystemExit('python discount319.py MATCHED_INPUT.json (use assertions)')
    obj=json.loads(Path(sys.argv[1]).read_text(encoding='utf-8-sig'))
    data=dict(rows=obj['rows'],book={t:v for t,v in obj['book'].items() if t in f.ST['outputs']})
    print(json.dumps(dict(discounts=experiment(data),holdout=benchmark(data)),indent=2,allow_nan=False))
