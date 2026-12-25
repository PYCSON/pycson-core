"""What wear would a *new* listing need? Optimistic scenario, not inventory.

Keep eight or nine physical signatures. Each prospective unit may be any
wear inside one recorded title and condition, at a fraction of that
condition's lowest ask. The two units may be the same title. Their prices,
availability and wear are not observations. No cross-time reconstruction.
"""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import json
from zipfile import ZipFile
import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import csc_matrix
import independent as ind

l=ind.l
C=ind.cs.CARD


def ranges(schema,kind):
    tier,prefix=l.TYPES[{'PYCSON314.1':'PYCSON37','archive32':'PYCSON32'}.get(kind,kind)]
    return {prefix+n:(a/100,b/100) for g,_,ins,_ in schema if g==tier for n,a,b in ins}


def templates(items,limits,inset=0.):
    """Map raw grade edges into normalized wear. Optionally shrink raw bounds."""
    if not 0<=inset<.5:
        raise ValueError('invalid inset')
    result={}
    for r in items:
        n=r.key[0]
        a,b=limits[n]
        raw=a+(b-a)*r.wear
        j=int(np.searchsorted(l.ro.EDGES[1:-1],raw,side='right'))
        key=(r.group,n,l.ro.GRADES[j])
        lo=(max(a,l.ro.EDGES[j])+inset-a)/(b-a)
        hi=(min(b,l.ro.EDGES[j+1])-inset-a)/(b-a)
        if lo<hi and (key not in result or result[key][0]>r.price):
            result[key]=(r.price,lo,hi)
    return result


def fit(data,limits,slots,price_ratio=.8,strict=False,inset=0.):
    """Rank all normalized bands. New floats are independent intervals so
    achievable sums form their interval sum. Closed upper limits can only
    help the optimistic screen. Recheck a strict interior before any use.
    """
    items,ex,bids=data
    if (slots not in (1,2) or not 0<=price_ratio<=1
        or len({r.key for r in items})!=len(items) or set(ex)&set(ind.EXCLUDE)):
        raise ValueError('invalid input')
    new=templates(items,limits,inset)
    best=None
    for lo,hi,active in l.windows(ex,bids,3,strict,allow_single=True):
        rows=[r for r in items if r.group in active]
        offers=[(key,d) for key,d in new.items() if key[0] in active]
        n,m=len(rows),len(offers)
        if n<10-slots or not m:
            continue
        groups=np.array([r.group for r in rows]+[key[0] for key,_ in offers])
        price=np.array([r.price for r in rows]+[d[0]*price_ratio for _,d in offers])
        low=np.array([r.wear for r in rows]+[d[1] for _,d in offers])
        high=np.array([r.wear for r in rows]+[d[2] for _,d in offers])
        def credit(rank):
            avg={g:sum(bids[t][rank-1] for t in ts)*C.sell/(10*len(ts)) for g,ts in active.items()}
            return np.array([avg[g] for g in groups])
        q3=credit(3)
        # Dual upper screen. A new unit can be repeated, a held signature cannot.
        slopes=ind.cs.SLOPES
        z=q3-C.buy*price-slopes[:,None]*np.where(slopes[:,None]>=0,low,high)
        upper=(np.partition(z[:,:n],n-10+slots,axis=1)[:,slots-10:].sum(axis=1)
               +slots*z[:,n:].max(axis=1)+10*slopes*np.where(slopes>=0,hi,lo)).min()-C.fixed-C.site
        if best and upper+1e-5<best['score']:
            continue
        # Last two variables are unused principal and the smaller payout.
        cons=[]
        lbs=[]
        ubs=[]
        def add(values,lb=-np.inf,ub=np.inf,tail=(0.,0.)):
            cons.append(np.r_[values,tail[0],tail[1]])
            lbs.append(lb)
            ubs.append(ub)
        add(np.r_[np.ones(n),np.zeros(m)],10-slots,10-slots)
        add(np.r_[np.zeros(n),np.ones(m)],slots,slots)
        add(low*10000,ub=1e5*hi)
        add(high*10000,lb=1e5*lo)
        add(price*C.spend,C.min_in,tail=(1.,0.))
        add(q3,0,tail=(0.,-1.))
        if strict:
            add(credit(2),1,tail=(0.,-1.))
            for g,ts in active.items():
                w=max(bids[t][2] for t in ts)*C.sell/(10*len(ts))
                add(.45*q3-w*(groups==g),0)
        res=milp(np.r_[C.buy*price,C.residual,-1.],
            integrality=np.r_[np.ones(n+m),0,0],
            bounds=Bounds(np.r_[np.zeros(n+m+1),-np.inf],np.r_[np.ones(n),np.full(m,slots),C.min_in,np.inf]),
            constraints=LinearConstraint(csc_matrix(cons),lbs,ubs),
            options={'time_limit':20.,'mip_rel_gap':0.})
        if res.status==2:
            continue
        if res.status!=0 or not np.isfinite(res.mip_dual_bound) or abs(res.fun-res.mip_dual_bound)>1e-5:
            raise ArithmeticError('unresolved search')
        counts=np.rint(res.x[:n+m]).astype(int)
        kept=[r for r,x in zip(rows,counts) if x]
        planned=[dict(group=g,skin=name,grade=grade,benchmark=p,raw_min=limits[name][0]+a*(limits[name][1]-limits[name][0]),
                      raw_max=limits[name][0]+b*(limits[name][1]-limits[name][0]))
                 for ((g,name,grade),(p,a,b)),qty in zip(offers,counts[n:]) for _ in range(qty)]
        mix={g:int(counts[groups==g].sum()) for g in active if counts[groups==g].sum()}
        held=sum(r.wear for r in kept)
        lower=max(lo*10-held,low[n:]@counts[n:])
        higher=min(hi*10-held,high[n:]@counts[n:])
        base=sum(r.price for r in kept)
        extra=sum(d['benchmark'] for d in planned)*price_ratio
        legs={title:(cnt/(10*len(active[g])),bids[title][:3]) for g,cnt in mix.items() for title in active[g]}
        net=[sum(w*v[j]*C.sell for w,v in legs.values())-C.cost([base+extra]) for j in range(3)]
        score=min(net[2],net[1]-1.) if strict else net[2]
        peak=max(w*v[2] for w,v in legs.values())/sum(w*v[2] for w,v in legs.values())
        if (len(kept)!=10-slots or len(planned)!=slots or any(x>1 for x in counts[:n])
            or lower>higher+1e-8 or abs(score+res.fun+C.fixed+C.site)>2e-5
            or abs(sum(w for w,v in legs.values())-1)>1e-7 or score>upper+2e-5
            or (strict and (peak>.4500001 or min(v[2] for _,v in legs.values())*.9506*.98<12))):
            raise ArithmeticError('recheck new supply scenario')
        if best is None or score>best['score']:
            best=dict(score=score,net=net,paid=extra,held_cost=base,mix=mix,proposed=planned,
                      held=dict(Counter(r.key[0] for r in kept)),legs=legs,peak=peak,
                      norm_sum_required=[float(lower),float(higher)],interval=[lo,hi])
    return best


def run(root,paths):
    with ZipFile(root/'PYCSON_313_replay.zip') as z:
        schema=json.loads(ind.cs.s.ab.read_member(z,'PYCSON_313_replay/app/schema.json'))
    output=defaultdict(list)
    for kind,data,_ in ind.panels(root,paths):
        limits=ranges(schema,kind)
        row={}
        for slots in (1,2):
            z=fit(data,limits,slots)
            row[str(slots)]=z
            if z and z['score']>0:
                row[str(slots)+'_strict']=fit(data,limits,slots,strict=True)
        output[kind].append(row)
        print(kind,len(output[kind]),[(k,round(v['score'],5) if v else None) for k,v in row.items()],flush=True)
    return output


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('reports',nargs='+',type=Path)
    args=p.parse_args()
    if args.out.suffix!='.json' or args.out.resolve() in {a.resolve() for a in args.reports}:
        p.error('separate output required')
    ind.reviewloop.write_json(args.out,run(args.folder,args.reports))
