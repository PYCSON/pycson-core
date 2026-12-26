"""Offline accumulation sensitivity. No fills, account access or market API.
A previously visible listing is not inventory. Never publish raw replay data.
"""
from collections import Counter,defaultdict
from itertools import combinations
from dataclasses import replace
import argparse
import json
import math
from pathlib import Path
import sourcing315 as s

PRIMARY=('Glove','Dreams & Nightmares','Snakebite')
FOWL='StatTrak™ Five-SeveN | Fowl Play (Field-Tested)'
XIANG='StatTrak™ CZ75-Auto | Xiangliu (Field-Tested)'
AUG='StatTrak™ AUG | Death by Puppy (Field-Tested)'
XOXO='StatTrak™ XM1014 | XOXO (Well-Worn)'
DUAL='StatTrak™ Dual Berettas | Melondrama (Field-Tested)'
TIMES='ABCD'


def union(panels):
    """Store D plus only potentially useful earlier offers, by venue."""
    if not panels or not panels[-1]:
        raise ValueError('last frame missing')
    def key(x):
        return x.name,x.raw,x.venue
    def best(seq):
        keep={}
        for obj in seq:
            if obj.marked or obj.venue not in s.WALLETS:
                raise ValueError('unobserved offer')
            k=key(obj)
            if k not in keep or keep[k].face>obj.face:
                keep[k]=obj
        return keep
    current=best(panels[-1])
    older=best(x for seq in panels[:-1] for x in seq)
    return list(current.values())+[replace(x,marked=True) for k,x in older.items()
            if k not in current or x.face<current[k].face]


def first_seen(panels,title):
    by_site={}
    for site in s.WALLETS:
        seen=set()
        seq=[]
        for frame in panels:
            z=[o for o in frame if o.title==title and o.venue==site]
            new=[o for o in z if o.raw not in seen]
            seen.update(o.raw for o in z)
            seq.append(dict(count=len(z),first_seen=len(set(o.raw for o in new)),
                            lowest=min((o.face for o in z),default=None),
                            lowest_new=min((o.face for o in new),default=None)))
        by_site[site]=seq
    return by_site


def history(panels,book):
    merged=union(panels)
    cases={}
    for name,kwargs in [('open',{}),('independent',dict(exclude=PRIMARY)),
                        ('no_P90',dict(cap=0)),('cheap',dict(forced={'Snakebite':7,
                                                                 'Dreams & Nightmares':3}))]:
        frames={}
        for slots in (0,1,2,10):
            z=s.solve(merged if slots else panels[-1],book,guard=True,prior_limit=slots,**kwargs)
            frames[slots]=z[0] if z else None
        cases[name]=frames
    return dict(observations={title:first_seen(panels,title) for title in (FOWL,XIANG,AUG,s.P90+' (Field-Tested)',DUAL,XOXO)},
                last_vs_earlier=cases)


def conditional(pool,book):
    """Allow one price change per marked signature, with re-selection.
    Recheck the same mix with higher pay-in costs and extra carry. Treat all
    external lots as early and reserve extra carry on discounted wallet items.
    """
    out={}
    for label,kw,points in [
        ('open',{},[(6,.05),(7,.06),(8,.06),(9,.06),(4,.10),(5,.10),(6,.10),(3,.15),(4,.15)]),
        ('independent',dict(exclude=PRIMARY),[(9,.06),(5,.10),(6,.10),(8,.10),(9,.10),
                                               (2,.15),(3,.15),(4,.15),(5,.15),(6,.15),(7,.15)]),
        ('no_P90',dict(cap=0),[(6,.10),(7,.10),(8,.10),(9,.10),(4,.15),(5,.15),(6,.15)])]:
        records=[]
        for slots,rate in points:
            z,picks=s.solve(pool,book,discount=(slots,rate),staged=True,guard=True,**kw)
            stressed=s.inspect(picks,book,load=.02,days=7)
            # Incremental carry on marked wallet purchases, without duplicating
            # the original 14 days or charging their funding fee twice.
            carry=sum(x.face for x in picks if x.marked and x.venue in s.WALLETS)*1.039*.05*7/365
            extra=stressed['cost']-z['cost']+carry
            z['stress_net']=[x-extra if x is not None else None for x in z['net']]
            z['original_net3']=s.inspect([replace(x,face=x.face/(1-rate)) if x.marked else x
                                       for x in picks],book)['net'][2]
            records.append(dict(slots=slots,rate=rate,**z))
        out[label]=records
    return out


def menu(feed,schema,pool):
    """Map the external, non-itemized indicators. Exclude old reference pages."""
    import re
    title_index={}
    for x in pool:
        slug=re.sub('[^a-z0-9]+','-',x.name[10:].lower()).strip('-')
        grade=x.title.rsplit(' (',1)[1][:-1]
        title_index[slug+('/'+grade.lower() if grade!='Field-Tested' else '')]=x
    valid=[]
    for slug,r in sorted(feed.items()):
        # The dated float-bracket section is just a freshness filter, not a
        # timestamp or synchronization certificate for the marketplace table.
        if r['date'] not in ('2026-12-24','2026-12-25','2026-12-26'):
            continue
        x=title_index[slug]
        a,h=schema[x.name]
        grade=x.title.rsplit(' (',1)[1][:-1]
        i=s.rv.L.ro.GRADES.index(grade)
        edges=s.rv.L.ro.EDGES
        low=max(0.,(edges[i]-a)/(h-a))
        high=min(1.,(edges[i+1]-a)/(h-a))
        if low>=high:
            raise ValueError('empty range')
        valid.append((x.title,x.group,low,high,r))
    return valid


def price_ceiling(data,book,mode,*,exclude=(),load=0.,days=0.,fee=0.,rank=3,support=None):
    """Optimistic anonymous price ceilings. Do NOT treat as usable depth.
    One per title, one per venue/title, and repeated venue lows intentionally
    answer different questions. Wear can land anywhere inside a listed grade.
    """
    import numpy as np
    from scipy.optimize import milp,LinearConstraint,Bounds
    if mode not in ('single','venues','repeat','week') or rank not in (3,4):
        raise ValueError('mode')
    active=s.groups(book)
    arr=[]
    for n,g,lo,hi,r in data:
        if g in exclude:
            continue
        if mode=='week':
            arr.append((n,g,lo,hi,'week',float(r['week'][0]),10))
            continue
        seen=set()
        for venue,price,count in sorted(r['entries'],key=lambda y:y[1]):
            if venue in seen:
                continue
            seen.add(venue)
            m=1 if count=='last one' else int(count.replace(',','').split()[0])
            if price<=0 or m<1:
                raise ValueError('indicator')
            arr.append((n,g,lo,hi,venue,float(price),min(10,m) if mode=='repeat' else 1))
            if mode=='single':
                break
    names={g for n,g,*_ in arr}
    windows={(lo,hi,tuple(sorted(sub))) for lo,hi,sub in s.rv.L.windows(
         {g:s.EX[g] for g in names},book,3,True,allow_single=True)}
    best=None
    factor=(1+load)*(s.HOLD+.05*days/365)
    for lo,hi,sub in sorted(windows):
        a=[x for x in arr if x[1] in sub and max(lo,active[x[1]][0])<min(hi,active[x[1]][1])]
        if sum(x[-1] for x in a)<10:
            continue
        u=sorted(set(x[4] for x in a)) if fee else []
        n=len(a)
        bins=sorted(set(x[0] for x in a)) if support is not None else []
        dim=n+len(u)+len(bins)+1
        obj=np.array([x[5]*factor for x in a]+[float(fee)]*len(u)+[0.]*len(bins)+[-1.])
        cash={r:np.array([sum(book[t][r-1] for t in active[x[1]][2])*s.C.sell/
               (10*len(active[x[1]][2])) for x in a]) for r in (2,3,4)}
        if best and np.max(cash[rank]-obj[:n])*10-s.C.fixed<best['guard']:
            continue
        A=[];B=[];D=[]
        def add(row,left=-math.inf,right=math.inf):
            A.append(list(row)+[0.]*(dim-len(row)))
            B.append(left)
            D.append(right)
        add([1.]*n,10,10)
        add([x[2]*1e4 for x in a],right=hi*1e5-.0001)
        add([x[3]*1e4 for x in a],left=lo*1e5+.0001)
        if bins:
            # At k copies, any wear sum must lie between the cheapest-to-
            # satisfy extrema of k distinct observed floats. Use supporting
            # lines to their convex/concave cumulative sums. Still an outer
            # bound, since an intermediate sum may not exist.
            for j,title in enumerate(bins):
                vals=support[title]
                count=min(len(vals),10)
                same=np.array([float(x[0]==title) for x in a])
                add(same,right=count)
                weight=[0.]*len(u)+[float(h==j) for h in range(len(bins))]
                for direction in (1,-1):
                    low=sorted(v*direction for v in vals)[:count]
                    run=0.
                    for i,wear in enumerate(low):
                        row=list(-wear*same)+[z*direction for z in weight]
                        add(row,left=run-i*wear)
                        run+=wear
            add([0.]*(n+len(u))+[1e4]*len(bins),lo*1.e5,hi*1.e5-.0001)
        for r in (2,rank):
            add([*cash[r]]+[0.]*(len(u)+len(bins))+[-1.],left=float(r==2))
        for g in sub:
            top=max(book[t][2] for t in active[g][2])*s.C.sell/(10*len(active[g][2]))
            add(.45*cash[3]-np.array([top*(x[1]==g) for x in a]),left=0.)
        for j,venue in enumerate(u):
            add([float(x[4]==venue) for x in a]+[0.]*j+[-10.],right=0.)
        limits=[x[6] for x in a]+[1.]*len(u)+[10.]*len(bins)+[np.inf]
        fit=milp(obj,integrality=[1]*(n+len(u))+[0]*(1+len(bins)),
                 constraints=LinearConstraint(np.array(A),B,D),
                 bounds=Bounds([0.]*(dim-1)+[-np.inf],limits),options=dict(mip_rel_gap=0.))
        if fit.status==2:
            continue
        if fit.status or abs(fit.fun-fit.mip_dual_bound)>1e-5:
            raise ArithmeticError('open bound')
        cnt=np.rint(fit.x[:n]).astype(int)
        picks=[x for x,j in zip(a,cnt) for _ in range(int(j))]
        if len(picks)!=10:
            raise ArithmeticError('count')
        sites=set(x[4] for x in picks)
        cost=sum(x[5]*factor for x in picks)+fee*len(sites)+s.C.fixed
        net=[float(cash[r]@cnt-cost) for r in (2,3,4)]
        value=min(net[0]-1,net[rank-2])
        if abs(value+fit.fun+s.C.fixed)>1.e-5:
            raise ArithmeticError('net')
        if best is None or best['guard']<value:
            best=dict(guard=value,net234=net,cost=cost,venues=len(sites),
                      counts=dict(Counter(x[0] for x in picks)),
                      mix=dict(Counter(x[1] for x in picks)),window=[lo,hi])
    return best


def screening(data,book,support=None):
    out={}
    for k,exclude in [('open',()),('no_Glove',('Glove',)),('independent',PRIMARY),
                      ('quiet',tuple(g for g in s.EX if g not in ('Snakebite','Dreams & Nightmares')))]:
        out[k]={}
        for name,mode,load,days,fee in [('once','single',0.,0,0.),('spread','venues',0.,0,0.),
                ('spread_fee','venues',.02,7,.35),('repeat','repeat',0.,0,0.),
                ('repeat_fee','repeat',.02,7,0.),('week','week',0.,7,0.),('week_fee','week',.02,7,0.)]:
            out[k][name]=price_ceiling(data,book,mode,exclude=exclude,load=load,days=days,fee=fee,support=support)
    return out


def observed(pool):
    """Conservative merge across source mirrors. This is an inventory sample."""
    groups=defaultdict(list)
    for x in pool:
        groups[x.title].append(x)
    out={}
    for n,lots in groups.items():
        end=-math.inf
        seq=[]
        for x in sorted(lots,key=lambda x:(x.raw-x.err,x.err)):
            if x.raw-x.err>end:
                seq.append(x.wear)
            end=max(end,x.raw+x.err)
        out[n]=sorted(seq)
    return out


def repriced(pool,book,data):
    """Floor-protected discount experiment. A markdown cannot go below the
    supplied reference, except if an actual quote is already lower. No new
    offers. A venue's own charge schedule is kept, even for simulated cuts.
    """
    ref={n:r['week'][0] for n,g,a,h,r in data}
    out={}
    for pct in (5,10,15,100):
        mod=[replace(x,face=min(x.face,max(x.face*(1-pct/100),ref.get(x.title,x.face))))
             for x in pool]
        out[pct]={}
        for name,kw in [('open',{}),('no_P90',dict(cap=0)),('independent',dict(exclude=PRIMARY)),
                        ('cheap',dict(exclude=tuple(g for g in s.EX if g not in ('Snakebite','Dreams & Nightmares'))))]:
            best,items=s.solve(mod,book,load=.02,days=7,guard=True,**kw)
            # Reserve another seven days on the wallet-funded inputs only.
            cost=sum(x.face for x in items if x.venue in s.WALLETS)*1.039*.05*7/365
            best['stress_net']=[x-cost if x is not None else None for x in best['net']]
            out[pct][name]=best
    return out


def ladder(pool,book,data):
    """Mix fixed, maximum number of distinct price improvements increases.
    Relax the extra wallet holding cost for the optimization, then deduct it
    on the chosen witness. The two figures bracket the post-carry optimum.
    """
    mix={'Dreams & Nightmares':8,'Snakebite':2}
    base=[x for x in pool if x.group in mix]
    ref={n:r['week'][0] for n,g,a,h,r in data}
    changes=[replace(x,face=max(.85*x.face,ref[x.title]),marked=True)
             for x in base if x.title in ref and x.face>ref[x.title]]
    out=[]
    for k in range(11):
        z,picks=s.solve(base+changes if k else base,book,guard=True,prior_limit=k,
                        forced=mix,load=.02,days=7)
        carry=sum(x.face for x in picks if x.venue in s.WALLETS)*1.039*.05*7/365
        stress=[v-carry if v is not None else None for v in z['net']]
        cap=z['net'][2]+z['cost']
        out.append(dict(limit=k,used=z['earlier_slots'],cost=z['cost']+carry,
                        net=stress,upper=z['net'],cash3=cap,loss3=z['loss'],
                        materials=z['materials'],sites=z['sites'],peak=z['peak'],
                        room=z['room'],wear=z['normalized'],
                        grade_counts=dict(Counter(x.title for x in picks if x.marked))))
    return out


def run(root,depth,public,feed):
    book=s.rv.validate(depth,True)
    panels=[s.read_pool(root,{},k) for k in TIMES]
    pool=s.read_pool(root,public)
    limits=s.rv.ds.prepare(root,'D','Cla_ST')[-1]
    rows=menu(feed,limits,pool)
    support=observed(union(panels)+[x for x in pool if x.venue=='public'])
    return dict(evidence='nonconcurrent_sensitivity',eligible_for_review=False,
                panels=history(panels,book),held=conditional(pool,book),
                price=screening(rows,book),support=screening(rows,book,support),
                reprice=repriced(pool,book,rows),ladder=ladder(pool,book,rows))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for arg in ('archive','depth','public','indicators'):
        parser.add_argument(arg,type=Path)
    args=parser.parse_args()
    def read(p):
        return json.loads(p.read_text(encoding='utf-8-sig'))
    print(json.dumps(run(args.archive,read(args.depth),read(args.public),read(args.indicators)),
                     indent=2,allow_nan=False,ensure_ascii=False))
