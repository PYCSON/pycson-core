"""Optimistic bounds on one or two NEW, independent, not-yet-observed items.
All non-new slots are discrete with wallet funding, and cross-site exclusions.
No proposed lot is reported as real or executable.
"""
from collections import Counter
from dataclasses import dataclass
import math

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix
import intake315 as intake
s=intake.s


@dataclass(frozen=True)
class Floor:
    title: str
    group: str
    price: float
    lo: float
    hi: float


def menu(raw, asks, sales, schema, granular=False):
    # Face price, before buyer fees. Hypothetical new channel adds 2% + carry.
    rows={}
    for x in raw+asks+sales:
        value=x.face_usd if isinstance(x,intake.Incoming) else x.face
        m,h=schema[x.name]
        k=s.rv.L.ro.GRADES.index(x.title.rsplit(' (',1)[1][:-1])
        low,high=s.rv.L.ro.EDGES[k:k+2]
        cell = math.floor(x.raw*100) if granular else None
        key = x.title, cell
        if key in rows and rows[key].price<=value:
            continue
        if granular:
            low=max(low,cell/100.)
            high=min(high,(cell+1)/100.)
        a=max(0.,(low-m)/(h-m))
        b=min(1.,(high-m)/(h-m))
        if not 0<=a<b<=1:
            raise ValueError('input support')
        rows[key]=Floor(x.title,x.group,value,a,b)
    return list(rows.values())


def solve(standard, floors, book, count, cut=0., joint=False, prior_rate=.028):
    """Rank-3 upper envelope. Let the new lots choose any float in their
    published exterior, including the endpoints. The two new lots may even
    repeat the same exterior minimum. Only the marked-up minimum is discounted.
    """
    if type(count)!=int or count not in (1,2) or not 0<=cut<=1 or not 0<=prior_rate<=1:
        raise ValueError('limits')
    if not floors or not all(0<=x.lo<x.hi<=1 and 0<x.price<=1e6 for x in floors):
        raise ValueError('floors')
    g=s.groups(book)
    rewards={k:[sum(book[t][j] for t in names)*s.C.sell/(10*len(names))
                for j in (1,2)] for k,(_,_,names) in g.items()}
    prices={x:x.price*(1+intake.PUBLIC)*s.HOLD for x in floors}
    # Branch by valid output-wear intersections, then discard only rows
    # whose directional upper bound cannot match the incumbent solution.
    work=[]
    slopes=np.r_[0.,np.geomspace(.01,400,22),-np.geomspace(.01,400,22)]
    for lo,hi,active in s.rv.L.windows(s.EX,book,3,True,allow_single=True):
        old=[x for x in standard if x.group in active]
        ins=[x for x in floors if x.group in active]
        if len(old)<10-count or not ins:
            continue
        v=np.array([rewards[x.group][1]-s.unit(x,prior_rate,0.) for x in old])
        D=v[None,:]-np.outer(slopes,[x.wear for x in old])
        fresh=np.array([rewards[x.group][1]-prices[x]*(1-cut) for x in ins])
        F=fresh[None,:]-slopes[:,None]*np.where(slopes[:,None]>=0,
                             [x.lo for x in ins],[x.hi for x in ins])
        top=np.partition(D,count-10,axis=1)[:,count-10:]
        best=F.max(axis=1)
        bounds=top.sum(axis=1)+count*best+10*slopes*np.where(slopes>=0,hi,lo)-s.C.fixed
        ub=np.min(bounds[:,None]+np.minimum(0.,D-top[:,[0]]),axis=0)
        uf=np.min(bounds[:,None]+F-best[:,None],axis=0)
        work.append((bounds.min(),lo,hi,old,ins,ub,uf))
    best=-math.inf
    answer=None
    for cap,lo,hi,old,fresh,ub,uf in sorted(work,key=lambda z:-z[0]):
        if cap<best-1e-6:
            continue
        old=[x for x,t in zip(old,ub) if t>=best-1e-6]
        fresh=[x for x,t in zip(fresh,uf) if t>=best-1e-6]
        if len(old)<10-count or not fresh:
            continue
        allrows=old+fresh
        n=len(old)
        m=len(allrows)
        w=m
        res=m+2
        short=m+4
        obj=[s.unit(x,prior_rate,0.)-rewards[x.group][1] for x in old]
        obj+=[prices[x]*(1-cut)-rewards[x.group][1] for x in fresh]
        obj+=[s.C.site]*2+[s.C.residual]*2+[1.]
        mat=[]; bl=[]; bh=[]
        def add(values,a=-np.inf,z=np.inf):
            mat.extend((len(bl),i,y) for i,y in values if y)
            bl.append(a); bh.append(z)
        def ones(seq):
            return [(i,1.) for i in seq]
        add(ones(range(n)),10-count,10-count)
        add(ones(range(n,m)),count,count)
        for ids in s.conflicts(old):
            add(ones(ids),z=1)
        for j,site in enumerate(s.WALLETS):
            ix=[i for i,x in enumerate(old) if x.venue==site]
            add(ones(ix)+[(w+j,-10)],z=0)
            add(ones(ix)+[(w+j,-1)],a=0)
            add([(i,old[i].face*s.C.spend) for i in ix]+[(res+j,1),(w+j,-s.C.min_in)],a=0)
        # A common value of the sum of all flexible normalized floats must
        # place the *whole* uncertainty range of the fixed lots in [lo,hi].
        # hi and grade endpoints are intentionally closed for a relaxation.
        add([(i,1e4*(x.wear-x.uncertainty)) for i,x in enumerate(old)]+
            [(n+i,1e4*x.hi) for i,x in enumerate(fresh)],a=1e5*lo)
        add([(i,1e4*(x.wear+x.uncertainty)) for i,x in enumerate(old)]+
            [(n+i,1e4*x.lo) for i,x in enumerate(fresh)],z=1e5*hi)
        add([(i,2e4*x.uncertainty) for i,x in enumerate(old)],z=1e5*(hi-lo))
        for group in set(x.group for x in allrows):
            names=g[group][2]
            peak=max(book[t][2] for t in names)*s.C.sell/(10*len(names))
            add([(i,.45*rewards[x.group][1]-(peak if x.group==group else 0.))
                 for i,x in enumerate(allrows)],a=0)
        if joint:
            add([(i,rewards[x.group][0]-rewards[x.group][1]) for i,x in enumerate(allrows)]
                +[(short,1.)],a=1.)
        rr,cc,v=zip(*mat)
        constraint=LinearConstraint(coo_matrix((v,(rr,cc)),shape=(len(bl),len(obj))).tocsc(),bl,bh)
        upper=[1]*n+[count]*(m-n)+[1.,1.,s.C.min_in,s.C.min_in,np.inf]
        ans=milp(obj,integrality=[1]*(m+2)+[0]*3,bounds=Bounds(np.zeros(len(obj)),upper),
                 constraints=constraint,options={'mip_rel_gap':0.,'time_limit':30.})
        if ans.status==2:
            continue
        if ans.status or abs(ans.fun-ans.mip_dual_bound)>1.e-5:
            raise ArithmeticError('open gap')
        if -ans.fun-s.C.fixed<=best:
            continue
        picks=[x for i,x in enumerate(old) if ans.x[i]>.5]
        addins=[x for i,x in enumerate(fresh) for _ in range(round(ans.x[n+i]))]
        if len(picks)!=10-count or len(addins)!=count or list(s.conflicts(picks)):
            raise ArithmeticError('invalid selection')
        mix=Counter(x.group for x in picks+addins)
        wallets=Counter()
        for x in picks:
            if x.venue in s.WALLETS:
                wallets[x.venue]+=x.face
        old_cost=s.C.cost(wallets.values())+sum(s.unit(x,prior_rate,0.) for x in picks if x.venue not in s.WALLETS)
        base=sum(prices[x] for x in addins)
        balance=[sum(rewards[t][j]*q for t,q in mix.items())-old_cost for j in range(2)]
        limit=min(balance[0]-1,balance[1]) if joint else balance[1]
        best=limit-base*(1-cut)
        need=max(10*max(g[t][0] for t in mix)-sum(x.wear-x.uncertainty for x in picks),sum(x.lo for x in addins))
        room=min(10*min(g[t][1] for t in mix)-sum(x.wear+x.uncertainty for x in picks),sum(x.hi for x in addins))
        if abs(best+ans.fun+s.C.fixed)>1.e-5 or need>room+1.e-9:
            raise ArithmeticError('invalid bound')
        answer=dict(score=best,cut=cut,mix=dict(mix),cost_before_new=old_cost,prior=sum(x.marked for x in picks),
                    floors=[(x.title,x.price,x.lo,x.hi) for x in addins],low=need,high=room,
                    new_bill=base,ceiling=limit)
    return answer


def threshold(pool, offers, book, count, joint=False, goal=0., start=None):
    # Iterative ratio optimization on the exact best affine price line.
    z=start or solve(pool,offers,book,count,joint=joint)
    if not z or z['score']>=goal-1.e-7:
        return z
    cut=1.
    for _ in range(24):
        cut=min(cut,1-(z['ceiling']-goal)/z['new_bill'])
        z=solve(pool,offers,book,count,cut,joint)
        if abs(z['score']-goal)<1.e-6:
            return z
        if z['score']<goal:
            if cut!=1.:
                raise ArithmeticError('nonmonotone')
            return None
    raise ArithmeticError('ratio did not converge')


def compare(raw,schema,book,base,offers,new,prior):
    """Project study. 'spot' permits no earlier purchases in the remaining
    eight or nine. Both price menus may refer to previously printed minima.
    """
    out={}
    for band in (False,True):
        floor=menu(raw,offers,prior,schema,band)
        runs=out['cells' if band else 'broad']={'count':len(floor)}
        for tag,inventory in [('spot',[]),('hist',prior)]:
            rows=base+new+inventory
            for count in (1,2):
                results=runs[tag+str(count)]={}
                for joint in range(count):
                    key='both' if joint else 'rank'
                    z=solve(rows,floor,book,count,joint=bool(joint))
                    results[key]=z
                    for goal in ([0.,-1.] if not joint and count==2 else [0.]):
                        results[key+str(int(goal))]=threshold(
                            rows,floor,book,count,bool(joint),goal,z)
    return out


if __name__=='__main__':
    import json
    print(json.dumps(compare(*intake.inputs()[:-1]),ensure_ascii=False,
                     indent=2,allow_nan=False))
