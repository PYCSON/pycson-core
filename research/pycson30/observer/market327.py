"""Offline lab only. Empirical support + 1/2 additions from an optimistic time-union.
Run with Python, NumPy and SciPy. The recorder does not import this module.
Every observed grade, price and float remains tied to its own material.
"""
import json, zipfile, sys, math
from collections import Counter,defaultdict
import numpy as np
from scipy.optimize import milp, Bounds, LinearConstraint
from scipy.sparse import coo_matrix
import fit317 as f
from fit317 import e
import ceiling326


def materials(archive):
    quote={}
    with zipfile.ZipFile(archive) as z:
        names=json.loads(z.read('manifest.json'))['names']
        def add(n,p,w,d):
            name=names[str(n)]
            if name not in f.ST['inputs'] or d not in ('instant','regular') or w is None or p is None: return
            if type(p)!=int or p<10: return
            key=(name,w)
            if key not in quote or p<quote[key]: quote[key]=p
        for line in z.open('scans.jsonl'):
            scan=json.loads(line)
            if scan[4]=='asks':
                for n,_,p,w,_,_,d in scan[7]['rows']:add(n,p,w,d)
        for line in z.open('events.jsonl'):
            _,_,_,n,_,kind,p,w,d,*_=json.loads(line)
            if kind in ('new','update'):add(n,p,w,d)
    return e.merge(e.item(f.ST,[name,'W',w,p/1000]) for (name,w),p in quote.items())


def cells(cash):
    edges={0,f.SCALE}; spans=[]
    for t in cash:
        g,a,b,k=f.ST['outputs'][t]
        l=max(0.,(e.target.EDGES[k]+(e.target.GUARD if k else 0)-a)/(b-a))
        h=min(1.,(e.target.EDGES[k+1]-(e.target.GUARD if k<4 else 0)-a)/(b-a))
        if l<h:
            lo,hi=math.ceil(l*f.SCALE),math.ceil(h*f.SCALE)
            edges.update((lo,hi)); spans.append((lo,hi,g,t))
    cuts=sorted(edges)
    for lo,hi in zip(cuts,cuts[1:]):
        out=defaultdict(list)
        for left,right,g,t in spans:
            if left<=lo<right: out[g].append(t)
        good={g:tuple(ts) for g,ts in out.items() if len(ts)==2 and len({t.rsplit(' (',1)[0] for t in ts})==2}
        if len(good)>=2:yield lo,hi,good


def solve(base,all_items,book,k,metric,reference=False):
    """Maximize third, minimum of three slacks, or that minimum with 1% stress.
    Cell prefilter relaxes key conflicts, concentration and wear. Within each
    role, even the best remaining r-1 offers must support a retained quote.
    """
    if k not in (1,2) or metric not in ('third','joint','stress'):raise ValueError('request')
    if any('falak' in x.skin.lower() for x in (*base,*all_items)):raise ValueError('scope')
    cash=f.proceeds(f.ST,book)
    mult=1.01 if metric=='stress' else 1.
    ranks=[1] if metric=='third' else [0,1,2]
    shifts=[1.,0. if metric=='third' else 2*e.EPS,0.]
    groups=defaultdict(list)
    for a,rows in enumerate((e.merge(base),e.merge(all_items))):
        for x in rows:groups[f.ST['inputs'][x.skin][0]].append((a,x))
    if any(x.price<500 for col in groups.values() for _,x in col):
        raise ValueError('top-up floor may bind, unsupported')
    tasks=[]
    for lo,hi,titles in cells(cash):
        v={g:tuple(sum(cash[t][i] for t in ts)/20 for i in range(3)) for g,ts in titles.items()}
        rows=[(role,x,g) for g in titles for role,x in groups[g]]
        if any(sum(q[0]==role for q in rows)<need for role,need in enumerate((10-k,k))):continue
        role=np.array([a for a,x,g in rows],dtype=bool)
        prices=np.array([x.price for a,x,g in rows],dtype=float)*e.BUY/1000
        scores=np.array([v[g] for a,x,g in rows])-mult*prices[:,None]
        if reference:
            # Price-only bounds. No wear penalty or warm start.
            bound=np.full(len(rows),np.inf)
            for i in ranks:
                threshold=[]; u=-mult*e.SITE-shifts[i]
                for a,need in enumerate((10-k,k)):
                    top=np.partition(scores[role==a,i],-need)[-need:]
                    threshold.append(min(top));u+=sum(top)
                cut=np.where(role,threshold[1],threshold[0])
                bound=np.minimum(bound,u+np.minimum(0.,scores[:,i]-cut))
            # Retain the original price-only cell ordering.
            vmax=min(sum(sum(np.partition(scores[role==a,i],-need)[-need:])
                         for a,need in enumerate((10-k,k)))-mult*e.SITE-shifts[i] for i in ranks)
            tasks.append((vmax,lo,hi,titles,rows,scores,bound))
            continue
        wear=np.array([x.norm/e.UNIT for a,x,g in rows])
        # Every feasible sum is in [lo, hi). Each lambda gives a valid
        # upper bound. Optimize it approximately only to reduce model size.
        bound=np.full(len(rows),np.inf)
        for rank in ranks:
            def envelope(lam,apply=False):
                tilted=scores[:,rank]-lam*wear
                u=lam*(hi if lam>=0 else lo)/e.UNIT-mult*e.SITE-shifts[rank]
                thresholds=[]
                for a,need in enumerate((10-k,k)):
                    side=tilted[role==a]
                    top=np.partition(side,-need)[-need:]
                    u+=sum(top);thresholds.append(min(top))
                if apply:
                    th=np.where(role,thresholds[1],thresholds[0])
                    np.minimum(bound,u+np.minimum(0.,tilted-th),out=bound)
                return u
            left,right=-120.,120.
            for _ in range(35):
                a=(2*left+right)/3;b=(left+2*right)/3
                if envelope(a)<envelope(b):right=b
                else:left=a
            for lam in (0.,(left+right)/2):envelope(lam,True)
        tasks.append((float(max(bound)),lo,hi,titles,rows,scores,bound))
    best=None; value=-math.inf; models=0; sizes=[]
    # Seed only with a feasible lower bound. Any k of its unique inputs can
    # be assigned to the union if that role offers the same or lower price.
    if not reference and len(base)<=4000:
        index={x.key:x.price for x in all_items}
        if all(index.get(x.key,math.inf)<=x.price for x in base):
            try:
                init=f.solve([x.export() for x in base],book)
                ref=init['best3' if metric=='third' else 'best']
                if ref:value=ref['net'][1] if metric=='third' else ref['margin']-(mult-1)*ref['cost']
            except e.Budget:pass
    for ub,lo,hi,titles,rows,scores,bound in sorted(tasks,key=lambda q:-q[0]):
        if ub<value-1e-6:continue
        keep=bound>=value-1e-6
        rows=[r for r,ok in zip(rows,keep) if ok]
        scores=scores[keep]
        n=len(rows); sizes.append(n)
        if n<10:continue
        idx=defaultdict(list);key=defaultdict(list)
        for j,(a,x,g) in enumerate(rows):idx[g].append(j);key[x.key].append(j)
        if len(idx)<2:continue
        ri=[];ci=[];vals=[];lower=[];upper=[]
        def line(seq,l=-np.inf,h=np.inf):
            for j,y in seq:
                if y:ri.append(len(lower));ci.append(j);vals.append(y)
            lower.append(l);upper.append(h)
        line(((j,1) for j in range(n)),10,10)
        line(((j,a) for j,(a,x,g) in enumerate(rows)),k,k)
        # Recheck strict upper endpoint in fixed point, reject numerical near misses.
        line(((j,x.norm/e.UNIT) for j,(a,x,g) in enumerate(rows)),lo/e.UNIT,hi/e.UNIT)
        for indices in key.values():
            if len(indices)>1:line(((j,1) for j in indices),h=1)
        rev={g:sum(cash[t][1] for t in titles[g])/20 for g in idx}
        for g,indices in idx.items():
            line(((j,1) for j in indices),h=9)
            peak=max((.55*cash[t][0]+.45*cash[t][1])/20 for t in titles[g])
            line(((j,(peak if g==h else 0.)-.45*rev[h]) for j,(_,x,h) in enumerate(rows)),h=1e-10)
        for i in ranks:
            line([(j,-y) for j,y in enumerate(scores[:,i])]+[(n,1)],h=-mult*e.SITE-shifts[i])
        for retries in range(40):
            mat=coo_matrix((vals,(ri,ci)),shape=(len(lower),n+1)).tocsc()
            res=milp(np.r_[np.zeros(n),-1.],integrality=np.r_[np.ones(n),0],
                 bounds=Bounds(np.r_[np.zeros(n),-np.inf],np.r_[np.ones(n),np.inf]),
                 constraints=LinearConstraint(mat,lower,upper),
                 options={'mip_rel_gap':1e-10,'time_limit':50})
            models+=1
            if res.status==2:break
            if not res.success:raise ArithmeticError(res.message)
            picks=np.flatnonzero(res.x[:n]>.5).tolist()
            chosen=[rows[j] for j in picks]; mix=Counter(g for a,x,g in chosen)
            if len(chosen)!=10 or sum(a for a,x,g in chosen)!=k or len({x.key for a,x,g in chosen})!=10:raise ArithmeticError('key')
            wear=sum(x.norm for a,x,g in chosen)
            names={g:titles[g] for g in mix}
            cost=f.old._bill(sum(x.price for a,x,g in chosen))
            result=f.recompute(mix,names,cash,cost)
            if not result or not lo<=wear<hi:
                line(((j,1) for j in picks),h=9)
                continue
            actual=(result['net'][1] if metric=='third' else result['margin']-(mult-1)*cost)
            if abs(actual+res.fun)>2e-6 or -res.mip_dual_bound>actual+2e-6:raise ArithmeticError('objective')
            if best is None or actual>value:
                value=actual
                best=dict(k=k,metric=metric,score=value,mix=mix,mean=wear/f.SCALE,cost=cost,
                          net=result['net'],stress_net=[u-.01*cost for u in result['net']],
                          face_base=sum(x.price for a,x,g in chosen if not a)/1000,
                          face_add=sum(x.price for a,x,g in chosen if a)/1000,
                          additions=[x.skin for a,x,g in chosen if a],outputs=names)
            break
        else:raise ArithmeticError('excessive near-boundary rejections')
    if best is None and value>-math.inf:raise ArithmeticError('lost feasible seed')
    return dict(best=best,cells=len(tasks),models=models,largest=max(sizes,default=0))


def main(archive,review,option=None):
    if option not in (None,"--reference"):raise ValueError("unknown mode")
    rows,book,known,stats=ceiling326.window(archive,review)
    base=e.merge(e.item(f.ST,row) for row in rows)
    candidates=materials(archive)
    summary=dict(note='Historical cross-time union, not executable. Fixed clean order-only exits. No assumed discounts.',
                 base=len(base),union=len(candidates),stats=stats,results=[])
    for metric in ('third','joint','stress'):
        for k in (1,2):
            z=solve(base,candidates,book,k,metric,reference=bool(option))
            summary['results'].append(z)
            print(metric,k,z,file=sys.stderr,flush=True)
    return summary

if __name__=='__main__':print(json.dumps(main(*sys.argv[1:]),ensure_ascii=False,indent=2,allow_nan=False))
