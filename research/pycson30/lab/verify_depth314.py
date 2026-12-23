"""Independent selective integer check. Requires scipy. See ceiling314 for the first pass.
Relax the minimum wear. An optimum reaching the lower limit needs no such relaxation.
Two venues or more, per-venue activation, spend shortfall, no replicated asset.
"""
from collections import Counter, defaultdict
from math import inf
from scipy.optimize import Bounds,LinearConstraint,milp
import numpy as np
from ceiling314 import BUY, SITE, SELL

RESIDUAL=.06584260273972603


def prune(rows,counts):
    # Same-site substitutions preserve fixed fees, and cost is monotone in each
    # spend. No lower wear constraint here. A skipped quote has n distinct
    # cheaper-or-equal witnesses when the pattern needs n in that series.
    d=defaultdict(list)
    keys=set()
    for s,i,v,p,w in rows:
        if not counts.get(s): continue
        if (v,i) in keys:raise ValueError('duplicate quote')
        keys.add((v,i))
        d[s,v].append((p,w,i))
    result=[]
    for (s,v),group in d.items():
        low=[]
        for p,w,i in sorted(group):
            if len(low)==counts[s] and low[-1]<=w:continue
            result.append((s,i,v,p,w))
            low=sorted(low+[w])[:counts[s]]
    return result


def solve(rows,book,mix):
    counts={v[0]:int(v[1:]) for v in mix.split()}
    items=prune(rows,counts)
    n=len(items)
    venues=sorted({r[2] for r in items})
    h=len(venues)
    dim=n+2*h
    goal=np.zeros(dim)
    goal[:n]=[BUY*x[3] for x in items]
    goal[n:n+h]=SITE
    goal[n+h:]=RESIDUAL
    mat=[];lo=[];hi=[]
    def bound(terms,lower,upper):
        line=np.zeros(dim)
        for k,v in terms:line[k]=v
        mat.append(line);lo.append(lower);hi.append(upper)
    for s,num in counts.items():
        bound([(j,1) for j,x in enumerate(items) if x[0]==s],num,num)
    bound([(j,x[4]) for j,x in enumerate(items)],0,3.795)
    grouped=defaultdict(list)
    for j,x in enumerate(items):
        grouped[x[1]].append(j)
    for js in grouped.values():
        if len(js)>1:bound([(j,1) for j in js],0,1)
    for u,venue in enumerate(venues):
        js=[j for j,x in enumerate(items) if x[2]==venue]
        bound([(j,1) for j in js]+[(n+u,-10)],-inf,0)
        bound([(j,1.03*items[j][3]) for j in js]+[(n+u,-5),(n+h+u,1)],0,inf)
    sol=milp(goal,integrality=[1]*(n+h)+[0]*h,
             bounds=Bounds(np.zeros(dim),[1]*(n+h)+[5]*h),
             constraints=LinearConstraint(mat,lo,hi),options={'mip_rel_gap':0.0,'time_limit':10})
    if sol.status==2:return None
    if sol.status!=0 or sol.mip_gap>1e-7:raise ArithmeticError('solver did not close')
    chosen=[x for x,y in zip(items,sol.x) if y>.5]
    assert len({x[1] for x in chosen})==len(chosen)==10
    assert Counter(x[0] for x in chosen)==counts
    spend=Counter()
    for s,i,v,p,w in chosen:spend[v]+=p
    cost=.99+sum(SITE+BUY*p+RESIDUAL*max(0.,5-1.03*p) for p in spend.values())
    assert abs(cost-(sol.fun+.99))<1e-5
    receipts=[count*book[s+str(j)][2]*SELL/20 for s,count in counts.items() for j in (0,1)]
    revenue=sum(receipts)
    mean=sum(x[4] for x in chosen)/10
    low=max(dict(F=.1505,M=.1905,Z=.1905,A=.2316,K=.1505,H=.215)[s] for s in counts)
    return dict(mix=mix,mean=mean,cost=cost,ev=revenue-cost,
                upper=revenue-sol.mip_dual_bound-.99+1e-5,
                in_band=low<=mean<.3795,peak=max(receipts)/revenue,
                remaining=len(items),chosen=chosen)
