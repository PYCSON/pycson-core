"""Reproducible offline B stress test. Public side quotes are optional.
No depth-only file is ever promoted to a simultaneous opportunity.
"""
import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.optimize import LinearConstraint, Bounds, milp
import basket315 as b
import replay315 as rp

RATE=0.0620137276952093  # External hypothesis from seven other matches only.


def capacity(rows,book,count=2,rate=RATE,days=7,extra=0.,flex=False):
    """Upper bound on MEAN third-order EV for distinct funded lots.
    Relax the partition into lots. All qualifying lots contain P, so every
    mean shares P's tight interval. Drop concentration constraints and allow
    equality at the wear ceiling, both favorable to the purchasing strategy.
    """
    if type(count)!=int or count<1 or not 0<=rate<1:
        raise ValueError('bad bound request')
    b.app.amount(days)
    b.app.amount(extra)
    book=b.app.ladder(b.B,book)
    kinds='PMFX' if flex else 'PM'
    unit={}
    for k in kinds:
        titles=[n for n,v in b.B['outputs'].items() if v[0]==b.G[k]]
        if not all(len(book[n])>=3 for n in titles):
            return None
        unit[k]=sum(book[n][2] for n in titles)*b.C.sell/(10*len(titles))
    offers=[o for o in rows if o.k in kinds and o.site=='W']
    if len({(o.k,o.raw) for o in offers})!=len(offers) or any(o.err for o in offers):
        raise ValueError('deduplicate W first')
    if len(offers)<count*10:
        return None
    lo,hi=b.BANDS['P']
    carry=1+.05*(14+days)/365
    mat=np.array([[1.]*len(offers),[int(o.k=='P') for o in offers],
                  [int(o.k=='M') for o in offers],[1e5*o.w() for o in offers]])
    objective=[o.price*1.039*(1-rate)*carry-unit[o.k] for o in offers]
    result=milp(objective,integrality=1,bounds=Bounds(0.,1.),
                constraints=LinearConstraint(mat,np.array([10,6,2,1e6*lo])*count,
                                             np.array([10,6,4,1e6*hi])*count),
                options={'mip_rel_gap':0.,'time_limit':15.})
    if result.status==2:
        return None
    if result.status or abs(result.fun-result.mip_dual_bound)>1e-5:
        raise ArithmeticError('unresolved capacity')
    return -result.mip_dual_bound/count-b.C.fixed-extra


def distinct(rows,book,rate=RATE,days=7):
    """Feasible sequential lower witness for two 6P/4M lots at common depth."""
    pool=[b.Offer(x.k,x.raw,x.price*1.039*(1-rate),'outside',days)
          for x in rows if x.site=='W' and x.k in 'PM']
    results=[]
    for i in range(2):
        z=b.solve(pool,book,require={'P':6,'M':4})
        if not z:
            break
        plan,parts=z
        results.append(plan['net'][2])
        pool=[x for x in pool if x not in parts]
    return results


def two_exits(book,net):
    """For the specified 6+4 pair only. Equal draws consume one q4 bid.
    Independent outputs, one unit per bid, no replenishment or price drift.
    Charging the withdrawal once is a separate sensitivity, not a default.
    """
    cash,_,weights=b.payout({'P':6,'M':4},book)
    if len(net)!=2 or cash[3] is None:
        return None
    reduction=sum(w*w*(book[n][2]-book[n][3])*b.C.sell for n,w in weights.items())
    single=(sum(net)-reduction)/2
    joint=single+b.C.fixed/2
    return dict(overlap_probability=sum(w*w for w in weights.values()),
                pair_depth_loss=reduction,separate_mean=single,joint_mean=joint,
                joint_mean_less_1pct=joint-.01*(cash[2]-reduction/2))


def menus(rows,book):
    result={}
    for label,kw in [('P6',dict(core={'P':6})),('P6M2',{}),('P6M3',dict(core={'P':6,'M':3})),
                     ('P6M4',dict(core={'P':6,'M':4}))]:
        r=b.proxy(rows,book,RATE,**kw)
        if not r:
            continue
        plan=r[0]
        result[label]=dict(q3=plan['net'][2],q4=plan['net'][3],gross_cost=plan['cost'],
                           paid=plan['core_bill'],mix=plan['counts'],loss=plan['loss_probability'],
                           net_after_1pct=plan['down_one'])
        for goal,rank in [(-1,3),(0,3),(-1,4)]:
            h=b.required(rows,book,goal,rank=rank,**kw)
            result[label][f'rate_q{rank}_{goal}']=h['fraction'] if h else None
    return result


def top(rows,p,m):
    return [o for k in b.G for o in sorted((x for x in rows if x.k==k),
            key=lambda x:(x.price,x.raw))[:{'P':p,'M':m}.get(k,50)]]


def study(root,depth,public=None):
    full=b.rv.validate(depth,True)
    book={n:full[n] for n in b.B['outputs']}
    out=dict(evidence='conditional_asynchronous_replay',executable=False,
             proxy_rate=RATE,coverage={},refill={},market={})
    for c in 'ABCD':
        raw=b.read_rows(rp.data(root,'fowl',c)['rows'])
        rows=[x for x in raw if x.site=='W']
        if c=='A':
            held=[x for x in b.proxy(rows,book,RATE)[1] if x.site=='core']
        refill=b.refill(rows,book,held)
        out['refill'][c]=[refill['best']['net'][2],refill['worst_single_loss']] if refill else None
        widths=out['coverage'][c]={}
        for p,m in [(50,50),(100,100),(100,200),(200,200)]:
            chosen=top(rows,p,m)
            eng=b.app.Engine('fowl',[[b.N[o.k],o.site,o.raw,o.price] for o in chosen],
                             focus=b.N['P'],six=True)
            z=eng.quote(book)['safe_third']
            widths[f'{p}/{m}']=z['net'][2] if z else None
    pools={'W':rows,'W+Market':raw}
    if public is not None:
        alt=[b.Offer(k,w,v,'outside',err=b.TOL) for k,seq in public.items() for w,v in seq]
        out['outside_counts']=dict(Counter(x.k for x in alt))
        pools['W+outside']=rows+alt
        pools['W+Market+outside']=raw+alt
    for name,a in pools.items():
        record=out['market'][name]={}
        for n,rule in [('free',{}),('F1',{'F':1}),('F2',{'F':2})]:
            z=b.solve(a,book,require=rule)
            if z:
                plan=z[0]
                record[n]=dict(net=plan['net'][2],venues=plan['venues'],
                               mix=plan['counts'],cost=plan['cost'])
    out['thresholds']=menus(rows,book)
    out['sequential']=distinct(rows,book)
    out['same_exit']=two_exits(book,out['sequential'])
    ref=out['market']['W']['free']['cost']-b.C.fixed
    for z in out['thresholds'].values():
        z['change_vs_best_W']=1-(z['gross_cost']-b.C.fixed)/ref
    out['sensitivity']={}
    for percent in (4,5,6):
        plan=b.proxy(rows,book,percent/100)[0]
        out['sensitivity'][percent]=dict(q3=plan['net'][2],q4=plan['net'][3],
                paid=plan['core_bill'],change_vs_best_W=1-(plan['cost']-b.C.fixed)/ref)
    out['pooled']={k:[capacity(rows,book,n,flex=flex) for n in range(1,5)]
                   for k,flex in [('P6M4',False),('six_P_flexible',True)]}
    return out


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('archive',type=Path)
    ap.add_argument('depth',type=Path)
    ap.add_argument('--public',type=Path,help='P/F arrays of [raw_float, all_in_usd]')
    a=ap.parse_args()
    def load(path):
        return json.loads(path.read_text(encoding='utf-8-sig'))
    print(json.dumps(study(a.archive,load(a.depth),load(a.public) if a.public else None),
                     allow_nan=False,indent=2))
