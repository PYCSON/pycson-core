"""Upper bound on surplus above $1/contract when sharing one deposit and one cashout.
No simulated repeat of scarce items. Uses rank one only. Secondary guide, never a fill.
"""
import argparse
from collections import defaultdict
from dataclasses import replace
import json
from pathlib import Path
from scipy.optimize import linprog, milp, Bounds, LinearConstraint
from scipy.sparse import coo_matrix
import costscreen as cs

SHARED=replace(cs.CARD,site=0,fixed=0,min_in=0,residual=0)


def capacity(source,viable):
    # A fractional union inside each window is more permissive than separate
    # ten-item contracts. Each identity is usable once over ALL windows.
    if not viable:
        return 0.
    entries=[]
    rhs=[]
    def add(pairs,r=0.):
        j=len(rhs)
        entries.extend((j,i,x) for i,x in pairs if x)
        rhs.append(r)
    used=defaultdict(list)
    sizes=[]
    obj=[]
    for window in viable:
        blocks=cs.eligible_rows(source,window)
        by=defaultdict(list)
        group=[]
        for g,j,p,w,delta in blocks:
            i=len(obj)
            obj.append(.1-delta*SHARED.buy)
            used[g,j].append((i,1.))
            by[g].append(i)
            group.append((i,w))
        sizes.append([i for i,w in group])
        add([(i,w-window['hi']) for i,w in group])
        add([(i,window['lo']-w) for i,w in group])
        for g,idx in by.items():
            add([(i,1.) for i in idx]+[(i,-.6) for i,w in group])
    for seq in used.values():
        add(seq,1.)
    a,b,c=zip(*entries)
    mat=coo_matrix((c,(a,b)),shape=(len(rhs),len(obj))).tocsc()
    result=linprog(obj,A_ub=mat,b_ub=rhs,bounds=(0,None),method='highs')
    if not result.success:
        raise ArithmeticError('LP did not finish')
    # Convert any dual residual into extra slack using x_i <= 1.
    import numpy as np
    y=np.maximum(-result.ineqlin.marginals,0.)
    lp=float(y@rhs+np.maximum(-np.array(obj)-mat.T@y,0.).sum())+1e-6
    # Require whole contracts in each band, still allow fractional items.
    from scipy.sparse import hstack, eye
    ids=[(j,i) for j,indices in enumerate(sizes) for i in indices]
    row,col=zip(*ids)
    m=len(sizes)
    ticks=coo_matrix((np.ones(len(ids)),(row,col)),shape=(m,len(obj)))
    masks=[LinearConstraint(hstack([mat,coo_matrix((len(rhs),m))]),-np.inf,rhs),
           LinearConstraint(hstack([ticks,-10*eye(m)]),0,0)]
    val=milp(obj+[0.]*m,integrality=[0]*len(obj)+[1]*m,bounds=Bounds(0,np.inf),
             constraints=masks,options={'time_limit':25.,'mip_rel_gap':0.})
    if val.status not in (0,1) or getattr(val,'mip_dual_bound',None) is None:
        return lp
    return min(lp,float(-val.mip_dual_bound)+1e-5)


def audit(rows,ex,book):
    source=dict(cs.prices(rows,'W'))
    windows=list(cs.envelopes(source,ex,book,SHARED))
    relevant=[v for v in windows if v['cap']>=1.]
    viable=[]
    best=None
    for v in relevant:
        witness=cs.resolve(rows,source,book,v,SHARED)
        if witness:
            viable.append(v)
            if not best or witness['first_scenario']>best['first_scenario']:
                best=witness
    return dict(initial=len(windows),relaxed=len(relevant),viable=len(viable),
                upper_excess=capacity(source,viable),best_before_fixed=best)


def classify(screen,results):
    """Decide on W-only batch capacity, not whether positive profits exist."""
    fixed=cs.CARD.site+cs.CARD.fixed
    covered=set(results)
    skipped={}
    for name in cs.s.ab.GROUPS:
        # A pooled upper with one fixed fee also bounds W. Add that fee
        # back to check whether a tier can contribute any surplus at all.
        if name not in covered:
            value=screen.get(name,{}).get('pooled_bound',{}).get('upper')
            if value is None or value+fixed>=1.:
                raise ValueError('missing batch coverage: '+name)
            skipped[name]=value+fixed
    total=sum(v['upper_excess'] for v in results.values())
    return dict(credit_before_fixed=total,fixed_once=fixed,shortfall=fixed-total,
                excluded_before_fixed=skipped,
                action='stop_under_model' if total<fixed else 'needs_disjoint_witness')


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('folder',type=Path)
    ap.add_argument('output',type=Path)
    ap.add_argument('screen',type=Path)
    args=ap.parse_args()
    observed=json.loads(args.screen.read_text(encoding='utf8'))
    result={}
    for group in cs.s.ab.GROUPS:
        cap=observed[group]['pooled_bound']['upper']
        if cap is not None and cap+cs.CARD.fixed+cs.CARD.site<1.:
            continue
        result[group]=audit(*cs.load(args.folder,'D',group))
        print(group,result[group]['upper_excess'],result[group]['viable'],flush=True)
    delivery=dict(tiers=result,verdict=classify(observed,result))
    args.output.write_text(json.dumps(delivery,allow_nan=False,indent=2)+'\n',encoding='utf8')
