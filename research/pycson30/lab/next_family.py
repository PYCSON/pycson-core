"""Screen for a different outlet family on first-only data, with two cheaper units."""
from pathlib import Path
import argparse
from collections import Counter
import numpy as np
from scipy.optimize import milp,Bounds,LinearConstraint
from scipy.sparse import coo_matrix
import independent as ind

cs=ind.cs
C=cs.CARD
S=cs.SLOPES
# Can these reach the second-order hurdle even at rank one?
TARGET=1.
BLOCK=(*ind.EXCLUDE,'Danger Zone','Gallery')
PARTS=((8,1.),(2,.80))


def candidates(src,ex,book):
    curves={}
    for g,(p,w,_) in src.items():
        ix=cs.s.shortlist(p,w,8)
        for cnt,scale in PARTS:
            a=p[ix]*scale+S[:,None]*w[ix]
            n=min(len(ix),cnt)
            curves[g,cnt]=np.partition(a,n-1,axis=1)[:,:n]
    for lo,hi,active in cs.l.windows(ex,book,1,False,allow_single=True):
        names={g:t for g,t in active.items() if g in src}
        if sum(len(src[g][0]) for g in names)<10:
            continue
        credits={g:sum(book[t][0] for t in ts)*C.sell/(10*len(ts)*C.buy) for g,ts in names.items()}
        # Removing the linking constraints is optimistic, so a signature can
        # appear on both lists here, but only once in the exact check below.
        bound=10*S*np.where(S>=0,hi,lo)
        last={}
        for cnt,_ in PARTS:
            v=np.concatenate([cr-curves[g,cnt] for g,cr in credits.items()],axis=1)
            chosen=np.partition(v,-cnt,axis=1)[:,-cnt:]
            bound+=chosen.sum(axis=1)
            last[cnt]=chosen.min(axis=1)
        lim=bound*C.buy-C.fixed-C.site
        yield float(lim.min()+cs.EPS),lo,hi,names,credits,lim,last


def refine(win,rows,src,book,target):
    cap,lo,hi,names,credits,lim,last=win
    blocks=[]
    order=np.argsort(lim)
    for cnt,scale in PARTS:
        threshold=last[cnt]+(target-lim-cs.EPS)/C.buy
        for g,cr in credits.items():
            p,w,idx=src[g]
            valid=np.arange(len(w))
            for j in order[:16]:  # fewer necessary cuts retains a superset
                valid=valid[cr-scale*p[valid]-S[j]*w[valid]>=threshold[j]-cs.EPS]
                if not len(valid):
                    break
            blocks.extend((g,idx[j],p[j],w[j],scale,cr-scale*p[j]) for j in valid)
    n=len(blocks)
    if n<10:
        return None
    sig={}
    ids=[sig.setdefault((g,i),len(sig)) for g,i,*_ in blocks]
    if len(sig)<10:
        return None
    group,idx,p,w,scale,credit=zip(*blocks)
    matrix=coo_matrix((np.r_[np.ones(n),np.array(w)*10000,np.ones(n)],
        (np.r_[np.array(scale)<1,np.ones(n)*2,3+np.array(ids)].astype(int),np.tile(np.arange(n),3))),
        shape=(3+len(sig),n)).tocsc()
    bounds=LinearConstraint(matrix,[8,2,lo*1e5,*[0]*len(sig)],[8,2,hi*1e5,*[1]*len(sig)])
    sol=milp(-np.array(credit),integrality=1,bounds=Bounds(0,1),constraints=bounds,
             options={'time_limit':20.,'mip_rel_gap':0.})
    if sol.status==2:
        return None
    if sol.status or not np.isfinite(sol.mip_dual_bound) or abs(sol.fun-sol.mip_dual_bound)>cs.EPS:
        raise ArithmeticError('uncertified integer result')
    if -sol.mip_dual_bound*C.buy-C.fixed-C.site<target-cs.EPS:
        return None
    picks=[blocks[i] for i in np.flatnonzero(sol.x>.5)]
    mix=Counter(r[0] for r in picks)
    paid=Counter()
    skins=Counter()
    discounted=[]
    for g,i,price,wear,f,_ in picks:
        u,v,raw,n=rows[g][i]
        if price!=min(u,v) or wear!=raw:
            raise ArithmeticError('quote mismatch')
        paid['W' if price==u else 'Market']+=price*f
        skins[n]+=1
        if f<1:
            discounted.append([n,float(price)])
    legs={t:(cnt/(10*len(names[g])),book[t][0]) for g,cnt in mix.items() for t in names[g]}
    mean=sum(x[3] for x in picks)/10
    gross=sum(w*v for w,v in legs.values())
    upper=gross*C.sell-sum(paid.values())*C.buy-C.fixed-C.site
    if (len(picks)!=10 or len({r[:2] for r in picks})!=10 or len(discounted)!=2 or
        abs(sum(w for w,v in legs.values())-1)>cs.EPS or not lo<=mean<=hi or
        abs(upper+sol.fun*C.buy+C.fixed+C.site)>cs.EPS or upper>cap+cs.EPS):
        raise ArithmeticError('check repricing')
    return dict(relaxed=upper,first=gross*C.sell-C.cost(paid.values()),mix=dict(mix),
                discounted=discounted,materials=dict(skins),spend=dict(paid),
                mean=mean,interval=[lo,hi],legs=legs)


def screen(rows,ex,book):
    ex={g:x for g,x in ex.items() if g not in BLOCK}
    book={n:q for n,q in book.items() if q and q[0]*.9506*.98>=12}
    src=dict(cs.prices({g:v for g,v in rows.items() if g in ex},'pooled_bound'))
    wins=sorted(candidates(src,ex,book),key=lambda w:-w[0])
    target=TARGET
    best=None
    checks=0
    for w in wins:
        if w[0]<target:
            break
        checks+=1
        hit=refine(w,rows,src,book,target)
        if hit is not None:
            target=max(target,hit['relaxed'])
            best=hit
    return dict(bands=len(wins),checked=checks,top_bound=wins[0][0] if wins else None,
                witness=best,status='audit_only' if best else ('below_target' if wins else 'unpriced'))


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('folder',type=Path)
    ap.add_argument('out',type=Path)
    args=ap.parse_args()
    if args.out.suffix!='.json':
        ap.error('separate JSON output required')
    output={}
    start=ind.reviewloop.binding(args.folder,'D')
    for tier in ind.reviewloop.GROUPS:
        z=screen(*cs.load(args.folder,'D',tier))
        output[tier]=z
        print(tier,z['bands'],z['checked'],z['top_bound'],z['witness'],flush=True)
    if start!=ind.reviewloop.binding(args.folder,'D'):
        raise ArithmeticError('source changed')
    ind.reviewloop.write_json(args.out,output)
