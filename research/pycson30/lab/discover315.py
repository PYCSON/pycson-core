"""Upper screen plus exact placement for one or two new listings.
Only the retained eight/nine units are observed. No synthetic depth.
"""
from collections import Counter
from pathlib import Path
import argparse
import json
import math
from zipfile import ZipFile
import numpy as np
from scipy.sparse import coo_matrix
from scipy.optimize import Bounds, LinearConstraint, milp
import next_family as nf
cs=nf.cs
C=cs.CARD
S=cs.SLOPES
OMIT=(*nf.BLOCK,'Spy Tech')


def prepare(root,code,tier):
    rows,ex,book=cs.load(root,code,tier)
    version='313' if code=='D' else '312'
    with ZipFile(root/('PYCSON_'+version+'_replay.zip')) as z:
        schema=json.loads(cs.s.ab.read_member(z,'PYCSON_'+version+'_replay/app/schema.json'))
    prefix='StatTrak™ ' if tier.endswith('_ST') else ''
    limits={prefix+n:(a/100,b/100) for t,_,ins,_ in schema if t==tier.split('_')[0] for n,a,b in ins}
    return rows,ex,book,limits


def sources(rows,limits,inset):
    # Each new listing must have an observed same-title condition for pricing.
    if not 0<=inset<.03:
        raise ValueError('inset')
    new={}
    for g,seq in rows.items():
        best={}
        for a,b,w,name in seq:
            quote=(min(a,b),'W' if a<=b else 'Market')
            best[name]=min(quote,best.get(name,(math.inf,'')))
        offers=[]
        for title,(p,site) in best.items():
            n,grade=title.rsplit(' (',1)
            k=cs.l.ro.GRADES.index(grade[:-1])
            a,b=limits[n]
            lo=(max(a,cs.l.ro.EDGES[k])+inset-a)/(b-a)
            hi=(min(b,cs.l.ro.EDGES[k+1])-inset-a)/(b-a)
            if lo<hi:
                offers.append((title,p,lo,hi,site))
        if offers:new[g]=offers
    return new


def supported(rows,step=.01):
    """Require two same-grade observations within a normalized 0.01 bin.
    Extrapolate neither side of that interval. Hypothetical new units can
    repeat a template, never an existing physical signature.
    """
    new={}
    for g,seq in rows.items():
        by={}
        for a,b,w,name in seq:
            key=(name,int(w/step))
            by.setdefault(key,[]).append((min(a,b),'W' if a<=b else 'Market',w))
        for (name,_),records in by.items():
            if len(records)<2:continue
            p,site,_=min(records)
            lo=min(v[2] for v in records)
            hi=max(v[2] for v in records)
            if lo<hi:new.setdefault(g,[]).append((name,p,lo,hi,site))
    return new


def build(rows,new):
    src=dict(cs.prices(rows,'pooled_bound'))
    curve=cs.curves(src,9)
    flexible={}
    for g,items in new.items():
        p,a,b=np.array([v[1:4] for v in items]).T
        flexible[g]=p,S[:,None]*np.where(S[:,None]>=0,a,b)
    return src,curve,flexible


def windows(inputs,ex,bids,slots,ratio):
    src,curve,flex=inputs
    if slots not in (1,2) or not 0<=ratio<=1:
        raise ValueError('arrival policy')
    m=10-slots
    cheap={g:(p*ratio+z).min(axis=1) for g,(p,z) in flex.items()}
    for lo,hi,active in cs.l.windows(ex,bids,1,False,allow_single=True):
        price={g:C.sell*sum(bids[n][0] for n in titles)/(10*len(titles)*C.buy)
               for g,titles in active.items() if g in src}
        if sum(len(src[g][0]) for g in price)<m or not (price.keys() & cheap.keys()):
            continue
        adj=np.concatenate([v-curve[g] for g,v in price.items()],axis=1)
        leaders=np.partition(adj,-m,axis=1)[:,-m:]
        fresh=np.max([price[g]-cheap[g] for g in price if g in cheap],axis=0)
        z=leaders.sum(axis=1)+slots*fresh+10*S*np.where(S>=0,hi,lo)
        cap=z*C.buy-C.fixed-C.site
        yield float(min(cap)+cs.EPS),lo,hi,active,price,cap,leaders.min(axis=1),fresh


def resolve(win,rows,src,new,bids,slots,ratio,target,seed=False,warm=True,peak=None):
    upper,lo,hi,active,value,cap,last,fresh=win
    cuts=(target-cap-cs.EPS)/C.buy-cs.EPS
    # Any omitted slope can only enlarge the retained set.
    js=np.argsort(cap)[:24]
    existing=[]
    offers=[]
    for g,v in value.items():
        p,w,idx=src[g]
        kk=np.arange(len(p))
        for j in js:
            kk=kk[v-p[kk]-S[j]*w[kk]>=last[j]+cuts[j]]
            if not len(kk):break
        existing.extend((g,float(p[k]),w[k],w[k],int(idx[k])) for k in kk)
        for i,(_,amount,a,b,_) in enumerate(new.get(g,[])):
            if np.all(v-ratio*amount-S[js]*np.where(S[js]>=0,a,b)>=fresh[js]+cuts[js]):
                offers.append((g,amount*ratio,a,b,i))
    # A restricted solve is only an incumbent, never an upper bound.
    # Raising the target to a feasible value makes later cuts much tighter.
    if warm and len(existing)>1200 and not seed:
        z=resolve(win,rows,src,new,bids,slots,ratio,target,True,peak=peak)
        if z and z['bound']>target+.01:
            return resolve(win,rows,src,new,bids,slots,ratio,z['bound']-1.e-5,False,False,peak)
    if seed and len(existing)>1200:
        slope=S[js[0]]
        def metric(r):
            return r[1]+r[2]*slope-value[r[0]]
        existing=sorted(existing,key=metric)[:500]
    n,m=len(existing),len(offers)
    if n<10-slots or m==0:return None
    choices=existing+offers
    costs=np.array([p-value[g] for g,p,*_ in choices])
    mats=[np.r_[np.ones(n),np.zeros(m)],np.r_[np.zeros(n),np.ones(m)],
          [x[2]*10000 for x in choices],[x[3]*10000 for x in choices]]
    low=[10-slots,slots,-np.inf,lo*1e5]
    high=[10-slots,slots,hi*1e5,np.inf]
    # Exploratory diversification constraint on first bids, never inferred depth.
    if peak is not None:
        if not 0<peak<=1:raise ValueError('peak')
        # Use one continuous total-proceeds variable. Eliminate dense
        # repeated revenue coefficients from all per-group peak tests.
        groups=sorted({c[0] for c in choices})
        mats=[np.r_[r,0.] for r in mats]
        mats.append([value[g]*C.buy/C.sell for g,*_ in choices]+[-1.])
        low.append(0.)
        high.append(0.)
        groupidx={g:len(mats)+i for i,g in enumerate(groups)}
        part={g:max(bids[t][0] for t in active[g])/(10*len(active[g])) for g in groups}
        # The common total can be positive only if each contribution is bounded.
        data,ii,jj=[],[],[]
        for i,row in enumerate(mats):
            for j,q in enumerate(row):
                if q!=0.:
                    data.append(q)
                    ii.append(i)
                    jj.append(j)
        for j,(g,*_) in enumerate(choices):
            data.append(part[g])
            ii.append(groupidx[g])
            jj.append(j)
        for g in groups:
            data.append(-peak)
            ii.append(groupidx[g])
            jj.append(n+m)
            low.append(-np.inf)
            high.append(0.)
        mats=coo_matrix((data,(ii,jj)),shape=(len(low),n+m+1)).tocsc()
        costs=np.r_[costs,0.]
    ub=np.r_[np.ones(n),np.full(m,slots)]
    integers=np.ones(n+m)
    if peak is not None:
        ub=np.r_[ub,np.inf]
        integers=np.r_[integers,0.]
    sol=milp(costs,integrality=integers,bounds=Bounds(0,ub),
             constraints=LinearConstraint(mats,low,high),
             options={'mip_rel_gap':0.,'time_limit':20.})
    if sol.status==2:return None
    if sol.status or not np.isfinite(sol.mip_dual_bound) or abs(sol.fun-sol.mip_dual_bound)>1e-5:
        if seed:return None
        raise ArithmeticError(f'unresolved bound {n} {m} {target} {upper}')
    if -sol.mip_dual_bound*C.buy-C.site-C.fixed<target-1.e-5:return None
    counts=np.rint(sol.x[:m+n]).astype(int)
    spend,held,mix=Counter(),Counter(),Counter()
    gaps=[]
    locked=0.
    for j,(g,p,a,b,i) in enumerate(choices):
        for _ in range(counts[j]):
            mix[g]+=1
            if j<n:
                u,v,w,name=rows[g][i]
                if counts[j]!=1 or p!=min(u,v):raise ArithmeticError('physical price')
                site='W' if p==u else 'Market'
                held[name]+=1
                locked+=w
            else:
                name,ref,_,_,site=new[g][i]
                gaps.append(dict(skin=name,price=p,benchmark=ref,site=site,interval=[a,b]))
            spend[site]+=p
    interval=[max(lo*10-locked,sum(x['interval'][0] for x in gaps)),
              min(hi*10-locked,sum(x['interval'][1] for x in gaps))]
    legs={t:[qty/(10*len(active[g])),bids[t][0]] for g,qty in mix.items() for t in active[g]}
    gross=sum(w*q for w,q in legs.values())
    optimistic=gross*C.sell-C.buy*sum(spend.values())-C.fixed-C.site
    if (abs(optimistic+sol.fun*C.buy+C.fixed+C.site)>1e-5 or optimistic>upper+1e-5
        or abs(sum(w for w,q in legs.values())-1)>1e-6 or sum(held.values())!=10-slots
        or len(gaps)!=slots or interval[0]>interval[1]+1e-8):
        raise ArithmeticError('witness')
    if peak is not None and max(w*q for w,q in legs.values())>gross*peak+1e-6:raise ArithmeticError('peak')
    return dict(bound=optimistic,first_if_available=gross*C.sell-C.cost(spend.values()),
                gross=gross,mix=dict(mix),other=dict(held),hypothetical=gaps,paid=dict(spend),
                required_normalized_sum=interval,band=[lo,hi],legs=legs,
                peak=max(w*q for w,q in legs.values())/gross)


def scan(mat,rows,ex,book,new,slots,ratio,threshold=0.,peak=None):
    wins=sorted(windows(mat,ex,book,slots,ratio),key=lambda w:-w[0])
    target=threshold
    hit=None
    checked=0
    for w in wins:
        if w[0]<target:break
        checked+=1
        z=resolve(w,rows,mat[0],new,book,slots,ratio,target,peak=peak)
        if z and (not hit or hit['bound']<z['bound']):
            target=max(target,z['bound'])
            hit=z
    return dict(bands=len(wins),checked=checked,
                upper=min(wins[0][0],target+.00002) if wins else None,
                threshold=threshold,relaxed_witness=hit)


def run(data,omit=OMIT,inset=None,cases=((1,.8),(2,.8)),floor=True,peak=None):
    rows,ex,b,limits=data
    rows={g:v for g,v in rows.items() if g not in omit}
    ex={g:v for g,v in ex.items() if g in rows}
    if floor:b={t:q for t,q in b.items() if q and q[0]*.9506*.98>=12}
    new=supported(rows) if inset is None else sources(rows,limits,inset)
    mat=build(rows,new)
    return {f'{slots}_{ratio}':scan(mat,rows,ex,b,new,slots,ratio,peak=peak) for slots,ratio in cases}


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--code',default='D',choices=list('ABCD'))
    p.add_argument('--groups',nargs='+',default=cs.s.ab.GROUPS,choices=cs.s.ab.GROUPS)
    p.add_argument('--whole-grade',action='store_true')
    p.add_argument('--peak',type=float)
    p.add_argument('--ratio',type=float,default=.8)
    args=p.parse_args()
    if args.out.suffix!='.json':p.error('output must be JSON')
    result={}
    for tier in args.groups:
        result[tier]=run(prepare(args.folder,args.code,tier),inset=.001 if args.whole_grade else None,peak=args.peak,
                          cases=((1,args.ratio),(2,args.ratio)))
        for k,r in result[tier].items():
            z=r['relaxed_witness']
            print(tier,k,r['bands'],r['checked'],r['upper'],z and z['first_if_available'],z and z['mix'],flush=True)
        nf.ind.reviewloop.write_json(args.out,result)
