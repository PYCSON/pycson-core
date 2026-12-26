"""Offline multi-venue B alternatives, grade- and order-depth-aware.
A cross-date comparison is a price sensitivity experiment, never a fill.
Inputs are public price/float pairs or the existing private replay.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from itertools import chain
import math
from pathlib import Path
import argparse
import json
import struct

import numpy as np
from scipy.optimize import milp, Bounds, LinearConstraint
from scipy.sparse import coo_matrix
import stock315 as st
import reverse315 as rv

C=rv.C
HOLD=1+.05*14/365
WALLETS=('W','Market')
P90='StatTrak™ P90 | Shallow Grave'
EX=rv.exits(rv.OUTPUTS)
TOL=1.2e-7


@dataclass(frozen=True)
class Lot:
    title: str
    group: str
    venue: str
    face: float
    wear: float
    uncertainty: float
    raw: float
    err: float=0.
    marked: bool=False

    def __post_init__(self):
        if (self.venue not in (*WALLETS,'public','proxy') or
            not 0<self.face<=1e6 or not 0<=self.err<=TOL or
            not 0<=self.wear-self.uncertainty<=self.wear+self.uncertainty<=1 or
            not 0<=self.raw-self.err<=self.raw+self.err<=1):
            raise ValueError('invalid offer')

    @property
    def name(self):
        return self.title.rsplit(' (',1)[0]

    def overlaps(self,x):
        return self.name==x.name and abs(self.raw-x.raw)<=self.err+x.err


def read_pool(root, public, batch='D'):
    data,start,end=st.panel(root,batch)
    lots=[]
    for (name,encoded),(w,m,u,title,g) in data.items():
        if g not in EX:
            continue
        for site,v in zip(WALLETS,(w,m)):
            if math.isfinite(v):
                lots.append(Lot(title,g,site,v,u,0.,struct.unpack('>f',encoded)[0]))
    schema=rv.ds.prepare(root,batch,'Cla_ST')[-1]
    names={r.name:r.group for r in lots}
    for title,pairs in public.items():
        name,grade=title.rsplit(' (',1)
        k=rv.L.ro.GRADES.index(grade[:-1])
        a,h=schema[name]
        if not title.endswith(')') or not title.startswith('StatTrak™ '):
            raise ValueError('name')
        for s,price in pairs:
            if not (type(s) is str and s.startswith('0.') and
                    len(s)>=9 and s[2:].isdigit() and type(price) in (int,float)):
                raise ValueError('public float must have seven digits or better')
            raw=float(s)
            if (raw-TOL<max(a,rv.L.ro.EDGES[k]) or raw+TOL>=min(h,rv.L.ro.EDGES[k+1])):
                raise ValueError('ambiguous input wear')
            lots.append(Lot(title,names[name],'public',price,(raw-a)/(h-a),TOL/(h-a),raw,TOL))
    return lots


def groups(book):
    """A single observed pair of output grades per supported collection."""
    out={}
    for g,skins in EX.items():
        bands=list(rv.L.windows({g:skins},book,3,True,allow_single=True))
        if not bands:
            continue
        if len(bands)!=1:
            raise ValueError('one observed grade per output required')
        lo,hi,m=bands[0]
        out[g]=(lo,hi,m[g])
    return out


def conflicts(lots):
    """Interval cliques. Mirrors and repeats count once, regardless of site."""
    by=defaultdict(list)
    for i,r in enumerate(lots):
        by[r.name].append((r.raw-r.err,r.raw+r.err,i))
    for seq in by.values():
        active=[]
        for left,right,i in sorted(seq):
            active=[(v,j) for v,j in active if v>=left]
            if active:
                yield [j for _,j in active]+[i]
            active.append((right,i))


def unit(x,load,days):
    if x.venue in WALLETS:
        return C.buy*x.face
    return x.face*(1+load if x.venue=='public' else 1.)*(HOLD+.05*days/365)


def inspect(picks,book,load=0.,days=0.,fixed=0.):
    """Recompute using only the chosen ingredients, without solver variables."""
    active=groups(book)
    if len(picks)!=10 or list(conflicts(picks)):
        raise ValueError('identity')
    counts=Counter(x.group for x in picks)
    lo=max(active[g][0] for g in counts)
    hi=min(active[g][1] for g in counts)
    mean=sum(x.wear for x in picks)/10
    err=sum(x.uncertainty for x in picks)/10
    if mean-err<lo-1e-10 or mean+err>=hi:
        raise ValueError('wear')
    p={n:q/(10*len(active[g][2])) for g,q in counts.items() for n in active[g][2]}
    paid=Counter()
    external=0.
    for x in picks:
        if x.venue in WALLETS:
            paid[x.venue]+=x.face
        else:
            external+=unit(x,load,days)
    if any(x.venue=='public' for x in picks):
        external+=fixed
    cost=C.cost(paid.values())+external
    cash=[sum(w*book[n][i]*C.sell for n,w in p.items()) if
          all(len(book[n])>i for n in p) else None for i in range(5)]
    peak=max(w*book[n][2]*C.sell for n,w in p.items())/cash[2]
    if peak>.45000001:
        raise ValueError('concentration')
    net=[None if v is None else v-cost for v in cash]
    return dict(cost=cost,net=net,guard=min(net[2],net[1]-1),mix=dict(counts),
                sites=dict(Counter(x.venue for x in picks)),
                materials=dict(Counter(x.title for x in picks)),peak=peak,
                loss=sum(w for n,w in p.items() if book[n][2]*C.sell<cost),
                normalized=mean,room=min(mean-err-lo,hi-mean-err),
                paid_public=sum(x.face for x in picks if x.venue=='public'),
                saving_to_target=max(0.,-1-net[2]),saving_to_even=max(0.,-net[2]))


def solve(pool,book,*,load=0.,days=0.,fixed=0.,cap=10,exclude=(),guard=False,
          lower=None,forced=None,limits=None,factor=1.,events=0,discount=(0,0.),guard_goal=0.,
          staged=False,prior_limit=None,rank=3,require_prior=False):
    """Highest rank-3/4 net or maximize min(q2-1,q_rank) with guard=True.
    Keep concentration on the original third order even when optimizing rank 4.
    With require_prior, prior_limit is an exact number of marked offers.
    Variable venue fees, venue activation, idle wallet balance and cross-site
    duplicate constraints are optimized together. The lower bound, when used,
    must be a known feasible result with identical costs and constraints.
    staged allows 1..9 hypothetical repricings. prior_limit uses the mark
    for archived observations instead. These modes cannot be combined.
    """
    if any(not 0<=v<1e6 for v in (load,days,fixed)) or type(cap)!=int or not 0<=cap<=10:
        raise ValueError('bad scenario')
    if type(events)!=int or events not in (0,1,2):
        raise ValueError('at most two distinct exit events')
    if not 0<factor<=1:
        raise ValueError('bad all-in factor')
    if not math.isfinite(guard_goal) or guard_goal>0 or (guard_goal and not guard):
        raise ValueError('guard_goal')
    if not isinstance(pool,(list,tuple)):
        pool=list(pool)
    slots,rate=discount
    if prior_limit is not None and (type(prior_limit)!=int or not 0<=prior_limit<=10 or slots):
        raise ValueError('bad earlier-offer limit')
    if (type(slots)!=int or not 0<=slots<=(9 if staged else 2) or not 0<=rate<1 or
        bool(slots)!=bool(rate) or (prior_limit is None and any(x.marked for x in pool))):
        raise ValueError('invalid discount')
    if (type(rank)!=int or rank not in (3,4) or (rank==4 and events)
            or (require_prior and prior_limit is None)):
        raise ValueError('rank / exact earlier count')
    limits=limits or {}
    active={g:z for g,z in groups(book).items() if g not in exclude and all(len(book[t])>=rank for t in z[2])}
    if forced and not set(forced)<=active.keys():
        return None
    if any(type(v)!=int or not 0<=v<=10 for v in chain(limits.values(),(forced or {}).values())):
        raise ValueError('quota')
    if forced and sum(forced.values())!=10:
        raise ValueError('ten slots')
    items=[x for x in pool if x.group in active and (not forced or x.group in forced) and
           (cap or x.name!=P90)]
    if slots:
        # A low quote is a hypothetical replacement for a regular quote.
        # Its float interval still conflicts with the original on every venue.
        items+= [replace(x,marked=True,face=x.face*(1-rate)) for x in items]
    def cash(g,j):
        names=active[g][2]
        return sum(book[t][j-1] for t in names)*C.sell/(10*len(names))
    credits={g:cash(g,rank) for g in active}
    # In one title a single incoming bid can move rank three no higher
    # than rank two. Upper bounds may allow every title to improve.
    optimistic={g:cash(g,2) if events else v for g,v in credits.items()}
    # Enumerate the observed exit intersections. In each, ten-slot
    # direction bounds retain every row capable of tying a feasible score.
    # A missing early witness triggers a wider pass automatically.
    groups_in={x.group for x in items}
    windows=set((lo,hi,frozenset(z)) for lo,hi,z in rv.L.windows(
        {g:EX[g] for g in active if g in groups_in},book,3,True,allow_single=True)
        if not forced or set(forced)<=z.keys())
    if not windows:
        return None
    slopes=np.r_[-np.geomspace(.05,300,23),0.,np.geomspace(.05,300,23)]
    result=None
    for attempt in ([lower] if lower is not None else [-5.,-16.,-math.inf]):
        best=attempt
        work=[]
        for lo,hi,names in sorted(windows,key=lambda q:(q[0],q[1],sorted(q[2]))):
            pool=[x for x in items if x.group in names]
            if len(pool)<10:
                continue
            # Discard minimum charges, conflicts and uncertainty only
            # for bounding. Direction times the mean is bounded at an end.
            margins=np.array([optimistic[x.group]-factor*unit(x,load,days) for x in pool])
            a=margins[None,:]-np.outer(slopes,[x.wear for x in pool])
            adjust=10*slopes*np.where(slopes>=0,hi,lo)-C.fixed
            # Select exactly slots marked rows, and 10-slots ordinary.
            # Relaxing identity only here may overestimate achievable net.
            # A row below its own block's cutoff displaces the last winner.
            blocks=[(slice(None),10)]
            if slots:
                base=len(pool)//2
                if base<10:
                    continue
                blocks=[(slice(0,base),10-slots),(slice(base,None),slots)]
            bounds=adjust.copy()
            for indices,count in blocks:
                margins_block=a[:,indices]
                best_rows=np.partition(margins_block,-count,axis=1)[:,-count:]
                bounds+=best_rows.sum(axis=1)
                margins_block-=best_rows[:,[0]]
            bound=bounds.min()+1e-6
            if bound<attempt:
                continue
            row_cap=(np.minimum(0.,a)+bounds[:,None]).min(axis=0)
            work.append((bound,lo,hi,pool,row_cap))
        for bound,lo,hi,pool,row_cap in sorted(work,key=lambda t:-t[0]):
            if bound<best:
                continue
            keep=[o for o,v in zip(pool,row_cap) if v>=best-1e-6]
            candidate=_window(keep,book,load,days,fixed,cap,guard,forced,limits,
                              active,credits,cash,lo,hi,factor,events,slots,guard_goal,prior_limit,rank,require_prior)
            if candidate is None:
                continue
            z=candidate[0]
            score=(min(z['net'][1]-1+guard_goal,z['net'][rank-1]) if guard else z['net'][rank-1])+(1-factor)*(z['cost']-C.fixed)
            if score>=best-1.e-7 and (not result or score>best):
                best=score
                result=candidate
        if result:
            return result
    if lower is not None:
        raise ArithmeticError('invalid supplied lower bound')
    return None


def _window(items,book,load,days,fixed,cap,guard,forced,limits,active,credits,cash,lo,hi,factor,events,slots,guard_goal,prior_limit,rank=3,require_prior=False):
    n=len(items)
    if n<10:
        return None
    by=defaultdict(list)
    for i,o in enumerate(items):
        by[o.group].append(i)
    if forced and not set(forced)<=by.keys():
        return None
    flag={k:n+i for i,k in enumerate((*WALLETS,'public'))}
    extra=n+len(flag)
    candidates=[(g,t) for g in sorted(by) for t in active[g][2]
                if events and book[t][1]>book[t][2]]
    for g,t in candidates:
        flag[t]=extra
        extra+=1
    bonus={t:extra+2+k for k,(g,t) in enumerate(candidates)}
    size=extra+3+len(candidates)
    mat,lb,ub=[],[],[]
    def add(seq,a=-math.inf,z=math.inf):
        mat.extend((len(lb),i,v) for i,v in seq if v)
        lb.append(a)
        ub.append(z)
    def ones(ids):
        return [(i,1.) for i in ids]
    add(ones(range(n)),10,10)
    if slots:
        add(ones(i for i,o in enumerate(items) if o.marked),slots,slots)
    elif prior_limit is not None:
        add(ones(i for i,o in enumerate(items) if o.marked),a=prior_limit if require_prior else 0,z=prior_limit)
    add(ones(i for i,o in enumerate(items) if o.name==P90),z=cap)
    for idx in conflicts(items):
        add(ones(idx),z=1)
    score=[(i,credits[o.group]) for i,o in enumerate(items)]
    if events:
        add(ones(flag[t] for g,t in candidates),z=events)
        for g,t in candidates:
            # Bonus is the post-fee increase in expected revenue.
            diff=(book[t][1]-book[t][2])*C.sell/(10*len(active[g][2]))
            add([(bonus[t],1.),(flag[t],-10*diff)],z=0)
            add([(bonus[t],1.)]+[(i,-diff) for i in by[g]],z=0)
            score.append((bonus[t],1.))
    add([(i,1e4*(x.wear-x.uncertainty)) for i,x in enumerate(items)],a=1e5*lo)
    add([(i,1e4*(x.wear+x.uncertainty)) for i,x in enumerate(items)],z=1e5*hi-1e-5)
    concentration=score if rank==3 else [(i,cash(o.group,3)) for i,o in enumerate(items)]
    for g,ids in by.items():
        titles=active[g][2]
        if forced:
            add(ones(ids),forced[g],forced[g])
        add(ones(ids),z=limits.get(g,10))
        for t in titles:
            peak=book[t][2]*C.sell/(10*len(titles))
            change=[(bonus[t],-1.)] if t in bonus else []
            add([(i,v*.45) for i,v in concentration]+[(i,-peak) for i in ids]+change,a=0)
    add(score+[(size-1,-1.)],a=0)
    if guard:
        add([(i,cash(o.group,2)) for i,o in enumerate(items)]+[(size-1,-1.)],a=1-guard_goal)
    obj=[unit(o,load,days) for o in items]+[0.]*len(flag)+[C.residual,C.residual]+[0.]*len(candidates)+[-1.]
    for t,s in enumerate((*WALLETS,'public')):
        ids=[i for i,o in enumerate(items) if o.venue==s]
        obj[flag[s]]=C.site if t<2 else fixed
        add(ones(ids)+[(flag[s],-10.)],z=0)
        add(ones(ids)+[(flag[s],-1.)],a=0)
        if t<2:
            add([(i,items[i].face*C.spend) for i in ids]+[(extra+t,1.),(flag[s],-C.min_in)],a=0)
    obj[:-1]=[factor*x for x in obj[:-1]]
    r,c,v=zip(*mat)
    result=milp(obj,integrality=[1]*extra+[0.]*(size-extra),
                bounds=Bounds([0.]*(size-1)+[-np.inf],[1.]*extra+[C.min_in]*2+[np.inf]*(1+len(candidates))),
                constraints=LinearConstraint(coo_matrix((v,(r,c)),shape=(len(lb),size)).tocsc(),lb,ub),
                options=dict(mip_rel_gap=0.,time_limit=25.))
    if result.status==2:
        return None
    if result.status or abs(result.mip_dual_bound-result.fun)>1e-5:
        raise ArithmeticError('open optimization gap')
    parts=[x for i,x in enumerate(items) if result.x[i]>.5]
    scenario=dict(book)
    orders={}
    for g,t in candidates:
        value=result.x[bonus[t]]
        if value<1.e-8:
            continue
        w=sum(o.group==g for o in parts)/(10*len(active[g][2]))
        simulated=book[t][2]+value/(w*C.sell)
        if simulated>book[t][1]+1e-5:
            raise ArithmeticError('impossible single bid')
        orders[t]=float(min(book[t][1],simulated))
        scenario[t]=sorted([*book[t],orders[t]],reverse=True)[:5]
    if len(orders)>events:
        raise ArithmeticError('too many events')
    check=inspect(parts,scenario,load,days,fixed)
    if events:
        check['hypothetical_bids']=orders
    if prior_limit is not None:
        check['earlier_slots']=sum(x.marked for x in parts)
        if check['earlier_slots']>prior_limit or (require_prior and check['earlier_slots']!=prior_limit):
            raise ArithmeticError('early count')
    elif sum(x.marked for x in parts)!=slots:
        raise ArithmeticError('discount count')
    if slots:
        check['simulated_slots']=dict(Counter(x.title for x in parts if x.marked))
    if (sum(x.name==P90 for x in parts)>cap or
        (forced and Counter(check['mix'])!=Counter(forced)) or
        any(check['mix'].get(k,0)>q for k,q in limits.items())):
        raise ArithmeticError('allocation')
    score=(min(check['net'][1]-1+guard_goal,check['net'][rank-1]) if guard else check['net'][rank-1])+(1-factor)*(check['cost']-C.fixed)
    if abs(score+result.fun+C.fixed)>1e-5:
        raise ArithmeticError('inconsistent witness')
    return check,parts


def threshold(pool,book,goal,start=None,**kw):
    """Minimum common all-in procurement reduction with optimal reselection.
    This changes the total procurement bill, not the list price of one slot.
    Repricing holds buyer depth and the dollar withdrawal charge constant.
    """
    frac=0.
    for i in range(24):
        result=start if start and i==0 else solve(pool,book,factor=1-frac,**kw)
        if not result:
            return None
        z,parts=result
        original=z['guard'] if kw.get('guard') else z['net'][2]
        budget=z['cost']-C.fixed
        revised=original+frac*budget
        if revised>=goal-1e-6 and (not frac or revised<=goal+1e-6):
            return dict(fraction=frac,net3=z['net'][2]+frac*budget,
                        before=z['cost'],mix=z['mix'],sites=z['sites'],
                        materials=z['materials'],q4=z['net'][3]+frac*budget
                        if z['net'][3] is not None else None)
        frac=max(0.,(goal-original)/budget)
        if frac>=1:
            raise ArithmeticError('need a positive-revenue witness')
    raise ArithmeticError('threshold unresolved')


def matching(pool):
    """Do not call matching nearby float intervals proof of ownership.
    Exclude ambiguous matches on both sides, including duplicate page rows.
    """
    from statistics import median
    w=defaultdict(list)
    ext=defaultdict(list)
    for x in pool:
        if x.venue=='W':
            w[x.title].append(x)
        if x.venue=='public':
            ext[x.title].append(x)
    out={}
    for title,seq in sorted(ext.items()):
        pairs=[]
        for x in seq:
            same=[y for y in w[title] if y.overlaps(x)]
            if (len(same)==1 and sum(y.overlaps(x) for y in seq)==1 and
                sum(y.overlaps(same[0]) for y in seq)==1):
                pairs.append((x.face,same[0].face))
        out[title]=dict(rows=len(seq),pairs=len(pairs))
        if pairs:
            ratio=sum(p for p,q in pairs)/sum(q for p,q in pairs)
            out[title].update(listed_saving=1-ratio,variable_saving=1-ratio/1.039,
                              median_variable=median(1-x/y/1.039 for x,y in pairs))
    return out


def sequential(pool,book,mix):
    """Single-use greedy stress. Exit book is held constant. No claim
    of independent replenishment, or optimal scheduling across rounds."""
    available=[x for x in pool if x.group in mix]
    ans=[]
    for _ in range(4):
        pair=solve(available,book,forced=mix)
        if pair is None:
            break
        z,used=pair
        ans.append(z['net'][2])
        available=[x for x in available if not any(t.overlaps(x) for t in used)]
    return ans


def moving_depth(pool,book):
    """One or two hypothetical new third-order levels, at distinct titles.
    Also contrast a specific case of two new Wildfire orders at the old top.
    Nothing is submitted anywhere, nor are identities assumed distinct.
    """
    results={}
    for label,kw in [('one',dict(events=1)),('two',dict(events=2)),
                     ('one_load',dict(events=1,load=.02)),('two_load',dict(events=2,load=.02)),
                     ('two_gate',dict(events=2,guard=True))]:
        z,parts=solve(pool,book,**kw)
        z['static_net3']=inspect(parts,book,kw.get('load',0.))['net'][2]
        results[label]=z
    title='StatTrak™ AWP | Wildfire (Well-Worn)'
    if len(book.get(title,()))>=3:
        moved={**book,title:book[title][:1]*2+book[title][:3]}
        for label,load in [('both_wildfire',0.),('both_wildfire_load',.02)]:
            z,parts=solve(pool,moved,guard=True,load=load)
            z['hypothetical_bids']={title:book[title][:1]*2}
            z['static_net3']=inspect(parts,book,load)['net'][2]
            results[label]=z
    return results


def discount_gate(pool,book,slots,*,exclude=(),load=0.,days=0.,goal=0.):
    """Smallest common discount on exactly one/two observed offers.
    With the observed order book unchanged, require q2 >= $1 as well
    as q3 >= goal. Re-optimize to rule out cheaper routes at each root.
    """
    if slots not in (1,2) or goal>0 or not math.isfinite(goal):
        raise ValueError('invalid target')
    rate=.2
    summary={}
    for i in range(15):
        plan=solve(pool,book,guard=True,exclude=exclude,load=load,days=days,
                   discount=(slots,rate) if rate else (0,0.),guard_goal=goal)
        if plan is None:
            return None
        z,parts=plan
        def metric(q):
            return min(q['net'][2]-goal,q['net'][1]-1)
        if not i:
            summary['at_20_percent']=z
        if abs(metric(z))<=1e-6 or (not rate and metric(z)>0):
            original=[replace(o,face=o.face/(1-rate),marked=False) if o.marked else o
                      for o in parts]
            marked=[o for o in parts if o.marked]
            return dict(**summary,threshold=rate,at_gate=z,
                        ceiling_face=sum(x.face for x in marked),
                        repriced_sites=dict(Counter(x.venue for x in marked)),
                        undiscounted=inspect(original,book,load,days))
        if not rate:
            raise ArithmeticError('zero price change did not pass')
        def test(f):
            trial=[replace(o,face=o.face*(1-f)/(1-rate)) if o.marked else o for o in parts]
            return metric(inspect(trial,book,load,days))
        if test(0.)>=0:
            rate=0.
        elif test(.999999)<0:
            if rate>=.999999:
                return None
            rate=.999999
        else:
            low,high=0.,.999999
            for j in range(35):
                mid=(low+high)/2
                if test(mid)>=0:
                    high=mid
                else:
                    low=mid
            rate=high
    raise ArithmeticError('unresolved discount threshold')


def discount_cases(pool,book):
    avoid=('Glove','Dreams & Nightmares','Snakebite')
    return {key:discount_gate(pool,book,slots,**kw) for key,slots,kw in [
            ('independent_single',1,dict(exclude=avoid)),
            ('independent_pair',2,dict(exclude=avoid)),
            ('independent_pair_load',2,dict(exclude=avoid,load=.02,days=7)),
            ('independent_pair_target',2,dict(exclude=avoid,goal=-1.)),
            ('open_pair',2,dict()),
            ('open_pair_load',2,dict(load=.02,days=7))]}


def pair_window(parts,book,limits):
    """A sufficient wear envelope for replacement of two discounted slots.
    Keep the other eight items unchanged. Intersect with the input grade.
    Budget assumes both replacements are public, with no extra site fee.
    """
    pair=[o for o in parts if o.marked]
    others=[o for o in parts if not o.marked]
    if len(pair)!=2 or pair[0].title!=pair[1].title or any(x.venue!='public' for x in pair):
        return None
    floor,ceiling=limits[pair[0].name]
    bands=groups(book)
    k=rv.L.ro.GRADES.index(pair[0].title.rsplit(' (',1)[1][:-1])
    edges=rv.L.ro.EDGES
    lo=10*max(bands[x.group][0] for x in parts)-sum(x.wear-x.uncertainty for x in others)
    hi=10*min(bands[x.group][1] for x in parts)-sum(x.wear+x.uncertainty for x in others)
    low=max(2*max(floor,edges[k]),2*floor+lo*(ceiling-floor))+2*TOL
    high=min(2*min(ceiling,edges[k+1]),2*floor+hi*(ceiling-floor))-2*TOL
    observed=sum(x.raw for x in pair)
    if not low<=observed<high:
        raise ArithmeticError('wear envelope')
    d=dict(title=pair[0].title,minimum=low,exclusive_maximum=high,
           nominal_sum=observed,face=sum(x.face for x in pair))
    for label,load,days in [('base',0.,0),('stress',.02,7)]:
        z=inspect(parts,book,load=load,days=days)
        u=(1+load)*(HOLD+.05*days/365)
        d[label]=dict(net=z['net'],max_face_both=d['face']+z['guard']/u,
                      max_face_fourth=d['face']+z['net'][3]/u if z['net'][3] is not None else None)
    return d


def fixed_pair_windows(pool,book,limits):
    out={}
    avoid=('Glove','Dreams & Nightmares','Snakebite')
    for key,exclude in [('independent',avoid),('open',())]:
        res=solve(pool,book,exclude=exclude,guard=True,discount=(2,.20))
        out[key]=pair_window(res[1],book,limits) if res else None
    return out


def report(root,depth,public):
    book=rv.validate(depth,True)
    pool=read_pool(root,public)
    w=[x for x in pool if x.venue=='W']
    results=dict(evidence='cross_date_sensitivity',eligible_for_review=False,
                 raw_by_site=dict(Counter(x.venue for x in pool)),matching=matching(pool),
                 known3=sum(len(v)>=3 for v in depth['known'].values()))
    records=results['comparison']={}
    independent={'CS20':6,'Prisma':4}
    small={'Dreams & Nightmares':3,'Snakebite':7}
    preferred={'Glove':6,'Dreams & Nightmares':3,'Snakebite':1}
    for name,mix in [('old',independent),('small',small),('main',preferred)]:
        for tag,items in [('W',w),('pooled',pool)]:
            plan=solve(items,book,forced=mix)
            records[name+'_'+tag]=plan[0] if plan else None
        if plan and records[name+'_W']:
            out=records[name+'_pooled']
            out['saving_same_mix']=1-(out['cost']-C.fixed)/(records[name+'_W']['cost']-C.fixed)
    results['removals']={name:sequential(pool,book,mix) for name,mix in
                          [('main',preferred),('small',small),('old',independent)]}
    results['fixed_mix_load']={name:{percent:solve(pool,book,forced=mix,load=percent/100)[0]['net'][2]
        for percent in (1,2,3,5,6)} for name,mix in [('main',preferred),('small',small),('old',independent)]}
    results['events']=moving_depth(pool,book)
    fees=results['fee_sensitivity']={}
    for percent in (0,1,2,3,5,6):
        kw=dict(load=percent/100)
        best=solve(pool,book,**kw)
        gate=solve(pool,book,guard=True,**kw)
        fees[percent]=dict(q3=best[0],guarded=gate[0])
        if percent in (0,2):
            for goal in (-1.,0.):
                fees[percent]['target_'+str(int(goal))]=threshold(pool,book,goal,best,**kw)
            fees[percent]['both']=threshold(pool,book,0.,gate,guard=True,**kw)
    # 6.20% on ten W slots is a separate hypothesis. It is never stacked
    # on observed public quotes. Additional seven days of carry remain.
    test=[replace(x,venue='proxy',face=x.face*1.039*(1-.0620137276952093)) for x in w]
    results['hypothesis']={cap:solve(test,book,cap=cap,days=7)[0] for cap in (10,5,4,3,0)}
    results['no_primary']=solve(pool,book,exclude=('Glove','Snakebite','Dreams & Nightmares'),
                                guard=True)[0]
    hold=results['additional_week']={}
    for cost in (0,2):
        z,parts=solve(pool,book,guard=True,days=7,load=cost/100)
        hold[cost]=z
    results['discount_cases']=discount_cases(pool,book)
    results['pair_windows']=fixed_pair_windows(pool,book,rv.ds.prepare(root,'D','Cla_ST')[-1])
    return results


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('archive',type=Path)
    ap.add_argument('depth',type=Path)
    ap.add_argument('public',type=Path,help='map exact title to [seven-digit float string, USD] rows')
    args=ap.parse_args()
    def read(p):
        return json.loads(p.read_text(encoding='utf-8-sig'))
    print(json.dumps(report(args.archive,read(args.depth),read(args.public)),indent=2,
                     allow_nan=False,ensure_ascii=False))
