"""Two-price states for each physical quote. Only one state can enter a basket.
This computes a target discount, never evidence the discount was offered.
"""
from collections import Counter
from dataclasses import replace

import numpy as np
import conditional315 as core


def upper(tiles,asks,rate,k,joint):
    """Relax identity, concentration, mixture and price-state conflicts to
    rule out tiles. For each tilted objective take 10-k plain and k sale lots.
    """
    slopes=np.r_[-np.geomspace(.08,400,28)[::-1],0.,np.geomspace(.08,400,28)]
    ids={}
    for x in asks:
        ids.setdefault(x.group,[]).append([x.face_usd*core.f.r.RATE,x.wear])
    cols={}
    for g,rows in ids.items():
        p,w=np.array(rows).T
        for factor,n in [(1.,10-k),(rate,k)]:
            data=factor*p[None,:]+slopes[:,None]*w[None,:]
            cols[g,n]=np.partition(data,n-1,axis=1)[:,:n] if len(rows)>=n else data
    for tile in tiles:
        lo,hi,groups,book=tile
        bound=np.inf
        for j in ((3,4,2) if joint else (3,)):
            revenue={g:sum(book[t][j][0] for t in names)*(1-core.e.LOSS)/20
                     for g,names in groups.items() if g in ids}
            if len(revenue)<2:
                bound=-np.inf
                break
            val=10*slopes*np.where(slopes>0,hi,lo)-core.e.EXTRA-(j==2)
            for n in (10-k,k):
                stack=np.hstack([cols[g,n]-r for g,r in revenue.items()])
                if stack.shape[1]<n:
                    val[:]=-np.inf
                    break
                val-=np.partition(stack,n-1,axis=1)[:,:n].sum(axis=1)
            bound=min(bound,val.min())
            if bound < -1e-6:
                break
        if bound>=-1e-6:
            yield tile


def target(asks,tiles,k,joint,initial=.66):
    if k not in (1,2) or not 0<initial<1:
        raise ValueError('threshold')
    if list(core.e.old.s.conflicts(asks)):
        raise ValueError('canonicalize asks first')
    # Start at a trial discount. Whenever feasible, move to the break-even
    # discount of this basket. Stop only when no other basket can improve it.
    rate=1.-initial
    for step in range(16):
        live=list(upper(tiles,asks,rate,k,joint))
        guide=None
        if live:
            use=set().union(*(t[2] for t in live))
            regular=[x for x in asks if x.group in use]
            marked=[replace(x,face_usd=x.face_usd*rate) for x in regular]
            # Replay adds an exclusion row for each original + cheaper twin.
            panel=core.f.Replay(regular+marked,[])
            panel.n=len(regular)
            orig={id(y):x for x,y in zip(regular,marked)}
            guide,v=core.best(panel,live,k=k,only_q3=not joint,rank=4 if joint else 3)
        if not guide or guide['margin'] < -1e-6:
            if step:
                raise ArithmeticError('lost break-even witness')
            return None
        selected=[orig[id(x)] for x in v if id(x) in orig]
        if len(selected)!=k or list(core.e.old.s.conflicts(v)):
            raise ArithmeticError('state')
        total=sum(x.face_usd for x in selected)
        delta=guide['margin']/(total*core.f.r.RATE)
        if abs(guide['margin'])<1e-6 or rate==1:
            # Keep the original eight or nine and replace only the specified
            # subset. The target range below is for normalized, summed wear.
            rest=[x for x in v if id(x) not in orig]
            l=10*guide['band'][0]-sum(x.wear-x.uncertainty for x in rest)
            h=10*guide['band'][1]-sum(x.wear+x.uncertainty for x in rest)
            safe=rate*total+(min(guide['net'][0]-1,guide['net'][1]-core.c.EPS,guide['net'][2])
                             -.01*guide['cost'])/(1.01*core.f.r.RATE)
            return dict(reduction=1-rate,price_before=total,combined_target=rate*total,
                        fixed=dict(Counter(x.title for x in rest)),
                        fixed_face=sum(x.face_usd for x in rest),
                        outputs=sorted(guide['outcomes']),band=guide['band'],
                        required_norm_sum=[max(0.,l),min(k,h)],
                        combined_joint_target_one_pct_cost_up=safe,
                        repriced=dict(Counter(x.title for x in selected)),
                        mix=guide['mix'],net_at_boundary=guide['net'],
                        qualified_tiles=len(live),steps=step+1)
        rate=min(1.,rate+delta)
    raise ArithmeticError('no convergence')


def run(asks,tiles):
    return core.f.r.audit.rounded({str(k):{name:target(asks,tiles,k,name=='joint')
                         for name in ('third','joint')} for k in (1,2)})
