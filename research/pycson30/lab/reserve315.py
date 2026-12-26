"""Two-stage 8+2 sensitivity and venue overlap. Offline only, no transactions.
Rank 3 objective on the worse completion. Receipts anonymized by aggregation.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import chain
from pathlib import Path
import argparse
import json
import math

import numpy as np
from scipy.optimize import milp, Bounds, LinearConstraint
from scipy.sparse import coo_matrix

import sourcing315 as s

W=s.WALLETS
PUB=('LIS','Land')
ALL=W+PUB
P=s.C
ROUTES={'open':(), 'apart':('Glove','Dreams & Nightmares','Snakebite'),
        'quiet':tuple(sorted(set(s.EX)-{'Dreams & Nightmares','Snakebite'}))}
BOTH=(W,PUB)


@dataclass(frozen=True)
class Ask:
    row: s.Lot
    site: str

    def __post_init__(self):
        if self.site not in ALL or self.row.marked or (
           self.row.venue!=('public' if self.site in PUB else self.site)):
            raise ValueError('venue')

    def unit(self,days,fee):
        return self.row.face*(1.039 if self.site in W else 1+fee)*carry(days)


def carry(days):
    return 1+.05*(14+days)/365


def residual(days):
    return P.residual+1.039*(carry(days)-s.HOLD)


def bill(items,days,fee,flat):
    by=Counter()
    for item in items:
        by[item.site]+=item.row.face
    return sum(x.unit(days,fee) for x in items)+sum(
        (.35*carry(days)+residual(days)*max(0.,5-amount)) if site in W
        else flat*carry(days) for site,amount in by.items())


def load_pool(root,lis,land):
    a=s.read_pool(root,lis)
    b=s.read_pool(root,land)
    return ([Ask(o,'LIS' if o.venue=='public' else o.venue) for o in a]+
            [Ask(o,'Land') for o in b if o.venue=='public'])


def overlap(pool):
    """Same-title near matches. Report only one-to-one matches for price differences."""
    by=defaultdict(lambda:defaultdict(list))
    for a in pool:
        by[a.site][a.row.title].append(a.row)
    left,right=by['LIS'],by['Land']
    stats={}
    for n in sorted(set(left)&set(right)):
        a,b=left[n],right[n]
        edges=[(i,j) for i,x in enumerate(a) for j,y in enumerate(b) if x.overlaps(y)]
        da,db=Counter(i for i,j in edges),Counter(j for i,j in edges)
        pairs=[(a[i].face,b[j].face) for i,j in edges if da[i]==db[j]==1]
        stats[n]=dict(LIS=len(a),Land=len(b),near=len(db),single=len(pairs),
                   lower=sum(y<x for x,y in pairs),same=sum(y==x for x,y in pairs),
                   lis_sum=sum(x for x,y in pairs),land_sum=sum(y for x,y in pairs))
    total={k:sum(q[k] for q in stats.values()) for k in next(iter(stats.values()),{})}
    return dict(both=len(stats),by_title=stats,common=total,
                counts=dict(Counter(a.site for a in pool)))


def ledger(batches,book,*,days=7.,fee=.02,flat=0.):
    """First set is common to every alternative. Only one later purchase is paid.
    Count each stage's funding separately. Charge withdrawal exactly once.
    """
    common=batches[0]
    if not 0<=len(common)<=10 or len(batches)<2 or list(s.conflicts(
            [a.row for a in chain.from_iterable(batches)])):
        raise ValueError('duplicate, wrong count or no plan')
    first=bill(common,days,fee,flat)
    out=[]
    for later in batches[1:]:
        sel=common+later
        z=s.inspect([a.row for a in sel],book)
        second=bill(later,0.,fee,flat)
        cost=first+second+P.fixed
        net=[v+z['cost']-cost if v is not None else None for v in z['net']]
        active=s.groups(book)
        prob={n:c/(10*len(active[g][2])) for g,c in z['mix'].items() for n in active[g][2]}
        lost=sum(p for n,p in prob.items() if book[n][2]*P.sell<cost)
        min3=min(book[n][2]*P.sell-cost for n in prob)
        out.append(dict(mix=z['mix'],late_bill=second,late=describe(later),cost=cost,net=net,
            room=z['room'],mean=z['normalized'],loss3=lost,worst3=min3,peak=z['peak'],
            price_drop_1pct=net[2]-.01*(net[2]+cost)))
    return dict(early_bill=first,early=describe(common),plans=out,net3=min(x['net'][2] for x in out))


def describe(items):
    return dict(sites=dict(Counter(a.site for a in items)),
                materials=dict(Counter(a.row.title for a in items)))


def shortlist(pool,bands,groups,prices,n,tail,lower,discount,late_cut):
    """Safe upper bound for a row: sum the best n early and 10-n late
    contributions with a linear wear penalty. Ignore activation, duplicates,
    minimum balances and peak. Keep ties and union across all grade windows.
    """
    if len(pool)<10:
        return [set(),set()]
    early,late=set(),set()
    slopes=np.r_[-np.geomspace(.05,300,22),0.,np.geomspace(.05,300,22)]
    for lo,hi,allowed in bands:
        ids=[i for i,x in enumerate(pool) if x.row.group in allowed]
        if len(ids)<10:continue
        def block(ix,count,d,scale):
            if not count:return np.zeros(len(slopes)),None
            if len(ix)<count:return None,None
            wear=[pool[i].row.wear for i in ix]
            val=[groups[pool[i].row.group][3]-prices[d][i]*scale for i in ix]
            m=np.asarray(val)[None,:]-np.outer(slopes,wear)
            top=np.partition(m,-count,axis=1)[:,-count:]
            return top.sum(axis=1),np.minimum(m-top[:,0:1],0.)
        tid=[i for i in ids if pool[i].site in tail]
        e,de=block(ids,n,0,1-discount)
        f,df=block(tid,10-n,1,1.-late_cut)
        if e is None or f is None:continue
        ub=e+f+10*slopes*np.where(slopes>=0,hi,lo)-P.fixed
        if ub.min()<lower-1e-6:continue
        for raw,delta,target in ((ids,de,early),(tid,df,late)):
            if delta is None:continue
            target.update(raw[j] for j in np.flatnonzero((ub[:,None]+delta).min(axis=0)>=lower-1e-6))
    return early,late


def solve(pool,book,*,exclude=(),n=8,tails=BOTH,days=7.,fee=.02,flat=0.,
          discount=0.,forced=None,guard=False,raw=False,inset=0.,late_cut=0.):
    """Maximize the worst third bid EV over disjoint completions.
    Each hypothetical reduction applies to its own all-in procurement bill,
    including funding and carry. Neither changes the fixed withdrawal.
    """
    if (type(n)!=int or not 0<=n<=10 or not tails or not 0<=inset<.05 or
        any(not set(t) or not set(t)<=set(ALL) for t in tails) or
        not 0<=days<=365 or not 0<=fee<=1 or not 0<=flat<=1000 or not 0<=discount<1 or not 0<=late_cut<1):
        raise ValueError('scenario')
    if forced and (sum(forced.values())!=10 or any(type(v)!=int or v<1 for v in forced.values())):
        raise ValueError('quantity')
    groups={g:(lo+inset,hi-inset,names,sum(book[t][2]*P.sell for t in names)/(10*len(names)))
            for g,(lo,hi,names) in s.groups(book).items() if g not in exclude and lo+inset<hi-inset
            and (not forced or g in forced)}
    if forced and not set(forced)<=set(groups):return None
    pool=[a for a in pool if a.row.group in groups]
    bands=list(s.rv.L.windows({g:s.EX[g] for g in groups},book,3,True,allow_single=True))
    prices=[[a.unit(d,fee) for a in pool] for d in (days,0.)]
    if not bands or len(pool)<n+(10-n)*len(tails):return None
    # Get a feasible score cheaply first, then re-open all candidates that
    # could improve it. The warm solve is never used as a bound by itself.
    guess=None
    for warm in [True,False]:
        floor= -math.inf if guess is None else guess['objective']-1.e-6
        if warm:floor=-11.
        costs=[min(.35,flat) if not set(t)<=set(W) else .35 for t in tails]
        kept=[shortlist(pool,bands,groups,prices,n,t,floor+((1.-late_cut)*f if n<10 else 0.),discount,late_cut) for t,f in zip(tails,costs)]
        sets=[set.intersection(*(r[0] for r in kept))]+[r[1] for r in kept]
        if len(sets[0])<n or any(len(x)<10-n for x in sets[1:]):continue
        if warm:
            for j,x in enumerate(sets):
                best=set()
                for g in groups:
                    ix=[i for i in x if pool[i].row.group==g]
                    for m in (0.,-2.,2.,-10.,10.):
                        best.update(sorted(ix,key=lambda i: prices[int(j>0)][i]+m*pool[i].row.wear)[:(12 if j==0 else 5)])
                sets[j]=best
        batches=[[pool[i] for i in sorted(x)] for x in sets]
        result=_fit(batches,groups,book,n,days,fee,flat,discount,forced,guard,late_cut)
        if result is None:continue
        z,chosen=result
        if warm:
            guess=z
            continue
        if z['objective']>=floor-1e-6:
            return (z,chosen) if raw else z
    if guess:raise ArithmeticError("lost feasible witness")
    return None


def _fit(batches,groups,book,n,days,fee,flat,discount,forced,guard,late_cut):
    # One binary per possible (item,stage), shared first eight, alternative
    # last pairs. Pay only the stages that occur in each realized path.
    lo=[];hi=[];integer=[];entries=[];left=[];right=[]
    def var(l=0.,h=1.,i=1):
        lo.append(l);hi.append(h);integer.append(i)
        return len(lo)-1
    def add(values,l=-np.inf,h=np.inf):
        entries.extend((len(left),k,v) for k,v in values if v)
        left.append(l);right.append(h)
    def ones(ids):return [(i,1.) for i in ids]
    objective=var(-np.inf,np.inf,0)
    batches_ids=[];bills=[];objects={}
    for j,items in enumerate(batches):
        ids=[var() for _ in items]
        objects.update(zip(ids,items))
        batches_ids.append(ids)
        count=n if j==0 else 10-n
        add(ones(ids),count,count)
        d=days if j==0 else 0
        pay=[(i,objects[i].unit(d,fee)) for i in ids]
        for site in ALL:
            ix=[i for i in ids if objects[i].site==site]
            if not ix or (site in PUB and not flat):continue
            on=var()
            add(ones(ix)+[(on,-count)],h=0.)
            add(ones(ix)+[(on,-1.)],l=0.)
            pay.append((on,(.35 if site in W else flat)*carry(d)))
            if site in W:
                change=var(0.,5.,0)
                add([(i,objects[i].row.face) for i in ix]+[(change,1.),(on,-5.)],l=0.)
                pay.append((change,residual(d)))
        bills.append(pay)
    all_ids=list(objects)
    for clique in s.conflicts([objects[i].row for i in all_ids]):
        add(ones(all_ids[k] for k in clique),h=1.)
    base=[(i,-v*(1-discount)) for i,v in bills[0]]
    for j,ix in enumerate(batches_ids[1:],1):
        ids=batches_ids[0]+ix
        cost=base+[(i,-v*(1.-late_cut)) for i,v in bills[j]]+[(objective,-1.)]
        revenue=[(i,groups[objects[i].row.group][3]) for i in ids]
        add(cost+revenue,l=P.fixed)
        if guard:
            cash2={g:sum(book[t][1]*P.sell for t in names)/(10*len(names))
                for g,(_,_,names,_) in groups.items()}
            add(cost+[(i,cash2[objects[i].row.group]) for i in ids],l=P.fixed+1.)
        low=[(i,1e4*(objects[i].row.wear-objects[i].row.uncertainty)) for i in ids]
        high=[(i,1e4*(objects[i].row.wear+objects[i].row.uncertainty)) for i in ids]
        used={}
        add(low,l=1.e5*min(w[0] for w in groups.values()))
        add(high,h=1.e5*max(w[1] for w in groups.values())-1.e-5)
        for g,(a,b,names,_) in groups.items():
            z=[i for i in ids if objects[i].row.group==g]
            if forced:add(ones(z),forced[g],forced[g])
            if not z:continue
            use=var()
            for other,vv in used.items():
                if a>=groups[other][1] or b<=groups[other][0]:add([(use,1.),(vv,1.)],h=1)
            used[g]=use
            add(ones(z)+[(use,-10.)],h=0.)
            add(ones(z)+[(use,-1.)],l=0.)
            add(low+[(use,-1e5*a)],l=0.)
            add(high+[(use,1e5*(1-b)+1.e-5)],h=1e5)
            peak=max(book[t][2]*P.sell for t in names)/(10*len(names))
            add([(i,.45*v) for i,v in revenue]+[(i,-peak) for i in z],l=0.)
    r,c,v=zip(*entries)
    mat=coo_matrix((v,(r,c)),shape=(len(left),len(lo))).tocsc()
    obj=np.zeros(len(lo));obj[objective]=-1.
    sol=milp(obj,integrality=integer,bounds=Bounds(lo,hi),
          constraints=LinearConstraint(mat,left,right),
          options=dict(mip_rel_gap=0.,time_limit=125.))
    if sol.status==2:return None
    if sol.status or abs(sol.fun-sol.mip_dual_bound)>1.e-5:
        raise ArithmeticError(f'unresolved optimum: {sol.message}')
    chosen=[[objects[i] for i in ids if sol.x[i]>.5] for ids in batches_ids]
    if len(chosen[0])!=n:raise ArithmeticError('stage')
    z=ledger(chosen,book,days=days,fee=fee,flat=flat)
    if forced and any(plan['mix']!=forced for plan in z['plans']):raise ArithmeticError('mix')
    for plan,late in zip(z['plans'],chosen[1:]):
        bound=[groups[g][:2] for g in plan['mix']]
        common=chosen[0]
        l,h=max(g[0] for g in bound),min(g[1] for g in bound)
        mins=sum(o.row.wear-o.row.uncertainty for o in common)
        maxs=sum(o.row.wear+o.row.uncertainty for o in common)
        plan['late_range']=[10*l-mins,10*h-maxs]
        if (sum(o.row.wear-o.row.uncertainty for o in late)<10*l-mins-1e-9 or
            sum(o.row.wear+o.row.uncertainty for o in late)>=10*h-maxs):
            raise ArithmeticError('inset')
        cash=[v+plan['cost'] for v in plan['net'][1:4] if v is not None]
        plan['early_paid']=z['early_bill']*(1-discount)
        plan['late_cap']=[min(cash[0]-1,v)-P.fixed-plan['early_paid'] for v in cash[1:]]
    first=z['early_bill']
    for plan in z['plans']:
        plan['adjusted']=[v+discount*first+late_cut*plan['late_bill'] if v is not None else None
                          for v in plan['net']]
    q3=min(p['adjusted'][2] for p in z['plans'])
    score=min(q3,min(p['adjusted'][1]-1 for p in z['plans'])) if guard else q3
    if abs(score+sol.fun)>1e-5:raise ArithmeticError('ledger')
    z.update(discount=discount,late_cut=late_cut,objective=score,adjusted3=q3)
    return z,chosen


def pair_gate(pool,book,*,discount=.06,seed=0.,**kw):
    """Uniform reduction of the paid last pair on either branch. At any
    solution the larger of its two required rates is a feasible upper bound.
    Re-optimize there until the maximum of the lower margins is zero.
    This is an all-in target, not a markdown on the two platform listings.
    """
    rate=seed
    for i in range(16):
        z=solve(pool,book,discount=discount,late_cut=rate,guard=True,**kw)
        if z is None:return None
        if abs(z['objective'])<1.e-6 or (rate==0 and z['objective']>=0):return z
        rate=max(0.,max(1.-p['late_cap'][0]/p['late_bill'] for p in z['plans']))
        if rate>=1:raise ArithmeticError('no feasible seed for pair gate')
    raise ArithmeticError('pair gate did not close')


def early_gate(pool,book,goal,**kw):
    """Early bill threshold for a rank-three target only."""
    rate=0.
    for _ in range(16):
        z=solve(pool,book,discount=rate,**kw)
        if not z:return None
        if abs(z['adjusted3']-goal)<1.e-6 or (rate==0 and z['adjusted3']>goal):
            return z
        rate=(goal-z['net3'])/z['early_bill']
        if not 0<=rate<1:raise ArithmeticError('need another seed')
    raise ArithmeticError('threshold unresolved')


def single(pool,book,exclude):
    """Cross-check with an independent one-stage solver. Flat fees are
    zero for the two public sites and both use the same loading rate.
    """
    seq=[x for x in pool if x.row.group not in exclude]
    out={}
    def case(key,items,**kw):
        pair=s.solve([x.row for x in items],book,load=.02,**kw)
        if not pair:return None
        z,sel=pair
        chosen=[next(y for y in items if y.row==o) for o in sel]
        plan=ledger([[],chosen],book)['plans'][0]
        if abs(plan['cost']-z['cost'])>1.e-6:raise ArithmeticError('ledger')
        out[key]=plan
        return chosen
    items=case('best',seq)
    if items is None:return None
    for name,sites in [('W',('W',)),('wallet',W),('LIS',('LIS',)),('Land',('Land',)),
                       ('three',(*W,'LIS')),('noLIS',(*W,'Land'))]:
        case(name,[o for o in seq if o.site in sites],forced=out['best']['mix'])
    for rate in (.04,.06):
        case(str(rate),seq,factor=1-rate)
    for j,o in enumerate(items):
        if o.site=='Land':
            case('remove_'+str(j),[v for v in seq if not v.row.overlaps(o.row)])
    for goal in [-1,0]:
        out['thr_'+str(goal)]=s.threshold([o.row for o in seq],book,goal,load=.02)
    return out


def run(pool,book,name):
    kw={'exclude':ROUTES[name]}
    z={'single':single(pool,book,ROUTES[name])}
    for key,opts in [('now',dict(n=0,tails=(ALL,))),('now3',dict(n=0,tails=(W+('LIS',),))),
                     ('free',dict(tails=(ALL,))),('reserve',{}),('flat',dict(flat=.35)),
                     ('test4',dict(discount=.04)),('test6',dict(discount=.06)),
                     ('safe',dict(discount=.06,inset=.001))]:
        z[key]=solve(pool,book,**kw,**opts)
    for key,goal in [('gap',-1.),('zero',0.)]:
        z[key]=early_gate(pool,book,goal,**kw)
    rate={'open':.03,'apart':.16,'quiet':.23}[name]
    for cut in ([6] if name=='quiet' else [6,4]):
        plan=pair_gate(pool,book,discount=cut/100,seed=rate,**kw)
        z['pair'+str(cut)]=plan
        if plan:rate=plan['late_cut']+.055
    return z


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ('archive','depth','lis','land'):p.add_argument(arg,type=Path)
    p.add_argument('--route',choices=sorted(ROUTES))
    p.add_argument('--overlap-only',action='store_true')
    args=p.parse_args()
    read=lambda f:json.loads(f.read_text(encoding='utf-8-sig'))
    book=s.rv.validate(read(args.depth),True)
    pool=load_pool(args.archive,read(args.lis),read(args.land))
    out=dict(evidence='asynchronous_sensitivity',eligible_for_review=False,overlap=overlap(pool))
    if not args.overlap_only:
        for name in ([args.route] if args.route else ROUTES):out[name]=run(pool,book,name)
    print(json.dumps(out,ensure_ascii=False,allow_nan=False,indent=2))
