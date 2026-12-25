"""Offline, first bid only. A bound may rule a tier out but cannot confirm one.
Explicit rate scenarios. No order submission, network, or private ID export.
"""
from collections import Counter
from pathlib import Path
from zipfile import ZipFile
import argparse
import json
import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix
import ladder314 as l
import surface314 as s

CARRY=1+.05*14/365
CARD=l.CostBasis(1.039*CARRY,.98*.985*.99,.99,.35*CARRY,1.039*CARRY-.985*.99,1.,5.)
GROSS=l.CostBasis(1.,1.,0.,0.,0.,1.,0.)
WALLET=l.CostBasis(1.,.98,0.,0.,0.,1.,0.)
NO_APP=l.CostBasis(1.,.94,0.,0.,0.,1.,0.)
SLOPES=np.r_[-np.geomspace(.0001,10000,75),0.,np.geomspace(.0001,10000,75)]
EPS=1e-6


def load(folder,code,group):
    v='313' if code=='D' else '312'
    with ZipFile(folder/('PYCSON_'+v+'_replay.zip')) as arc:
        raw,o,b=s.read(arc,v,code,group,verify_panel=True)
    def label(g):
        return g.removeprefix('The ').removesuffix(' Collection')
    rows={label(g):z for g,z in raw.items() if g not in s.ab.EXCLUDE}
    ex={label(g):[(name,float(a/100),float(b/100)) for name,a,b in vs]
        for g,vs in o.items() if label(g) in rows}
    return rows,ex,{n:[x/1000] for n,x in b.items() if x>0}


def prices(rows,mode):
    for g,seq in rows.items():
        a,b,w=np.array([x[:3] for x in seq]).T
        price=a if mode=='W' else np.minimum(a,b)
        valid=np.isfinite(price)
        if valid.any():
            yield g,(price[valid],w[valid],np.flatnonzero(valid))


def curves(source,max_per=6):
    result={}
    for g,(p,w,_) in source.items():
        # Only for lower bounds. max_per cheaper rows on each side dominate a row
        # for every single slope. Do not remove it from the integer problem.
        keys=s.shortlist(p,w,max_per)
        z=SLOPES[:,None]*w[keys]+p[keys]
        k=min(len(keys),max_per)
        result[g]=np.partition(z,k-1,axis=1)[:,:k]
    return result


def envelopes(source,ex,book,basis=CARD,*,max_per=6,target=1.):
    # Optimize gross - proportional cost less one fixed fee. A pooled quote is
    # optimistic: charge only one site, ignore trapped change and residuals.
    if type(max_per) is not int or not 1<=max_per<=10 or not np.isfinite(target):
        raise ValueError('unsupported panel policy')
    cc=curves(source,max_per)
    rate=basis.sell/basis.buy
    for lo,hi,active in l.windows(ex,book,1,False,allow_single=max_per==10):
        names={g:v for g,v in active.items() if g in source}
        if len(names)*max_per<10:
            continue
        credits={g:sum(book[n][0] for n in v)*rate/(10*len(v)) for g,v in names.items()}
        arr=np.concatenate([credits[g]-cc[g] for g in names],axis=1)
        if arr.shape[1]<10:
            continue
        top=np.partition(arr,-10,axis=1)[:,-10:]
        z=10*SLOPES*np.where(SLOPES>=0,hi,lo)+top.sum(axis=1)
        lim=z*basis.buy-basis.fixed-basis.site
        yield dict(lo=lo,hi=hi,names=names,credits=credits,cap=float(lim.min())+EPS,
                   max_per=max_per,target=target,threshold=top.min(axis=1)+(target-lim-EPS)/basis.buy)


def eligible_rows(source,window):
    # Only answers whether the specified target at rank one is possible. Forcing an item with
    # lower reduced credit displaces at least the 10th provisional credit.
    blocks=[]
    for g,credit in window['credits'].items():
        p,w,idx=source[g]
        keep=np.ones(len(p),bool)
        for slope,cut in zip(SLOPES,window['threshold']):
            keep &= credit-p-slope*w>=cut-EPS
        for i in np.flatnonzero(keep):
            blocks.append((g,idx[i],p[i],w[i],credit-p[i]))
    return blocks


def resolve(rows,source,book,window,basis=CARD,*,review=None):
    max_per=window['max_per']
    target=window['target']
    blocks=eligible_rows(source,window)
    if len(blocks)<10:
        return None
    count=len(blocks)
    lo,hi=window['lo'],window['hi']
    groups,keys,price,wear,weights=zip(*blocks)
    groups=np.array(groups)
    gs,ids=np.unique(groups,return_inverse=True)
    # Three entries per item regardless of how many collections are active.
    ij=np.r_[np.zeros(count,int),np.ones(count,int),2+ids]
    mat=coo_matrix((np.r_[np.ones(count),np.array(wear)*10000,np.ones(count)],
                    (ij,np.tile(np.arange(count),3))),shape=(2+len(gs),count)).tocsc()
    box=LinearConstraint(mat,[10,lo*1e5,*[0]*len(gs)],[10,hi*1e5,*[max_per]*len(gs)])
    # Inclusive high endpoint is an upper relaxation. Recheck witnesses.
    sol=milp(-np.array(weights),integrality=1,bounds=Bounds(0,1),constraints=box,
             options={'time_limit':20.,'mip_rel_gap':0.})
    if sol.status==2:
        return None
    if (sol.status!=0 or getattr(sol,'mip_dual_bound',None) is None
            or not np.isfinite([sol.fun,sol.mip_dual_bound]).all()
            or abs(sol.fun-sol.mip_dual_bound)>EPS):
        raise ArithmeticError('unresolved first-bid test')
    if -sol.mip_dual_bound*basis.buy-basis.fixed-basis.site<target-EPS:
        return None
    picks=[blocks[i] for i in np.flatnonzero(sol.x>.5)]
    mix=Counter(r[0] for r in picks)
    mean=float(np.mean([r[3] for r in picks]))
    if len(picks)!=10 or max(mix.values())>max_per or not (lo<=mean<hi or mean==hi==1.):
        raise ArithmeticError('recheck the wear boundary')
    asks=Counter()
    materials=Counter()
    for g,j,p,w,_ in picks:
        a,b,_,n=rows[g][j]
        asks['W' if p==a else 'Market']+=float(p)
        materials[n]+=1
    legs={title:(qty/(10*len(window['names'][g])),book[title][0])
          for g,qty in mix.items() for title in window['names'][g]}
    gross=sum(prob*q for prob,q in legs.values())
    net=gross*basis.sell-basis.cost(asks.values())
    optimistic=gross*basis.sell-sum(asks.values())*basis.buy-basis.fixed-basis.site
    if (abs(optimistic-(-sol.fun*basis.buy-basis.fixed-basis.site))>EPS
            or optimistic>window['cap']+EPS or abs(sum(p for p,_ in legs.values())-1)>EPS):
        raise ArithmeticError('recheck first bid and payout weights')
    result=dict(interval=[lo,hi],mean=mean,mix=dict(mix),materials=dict(materials),paid=dict(asks),
                top_gross=gross,first_scenario=net,relaxed=optimistic,
                share=max(w*q for w,q in legs.values())/gross,
                under12=sum(w for w,q in legs.values() if q*.9506*.98<12.),
                ranks=[net,None,None])
    if review is not None:
        review(result,[(g,int(j)) for g,j,*_ in picks])
    return result


def screen(rows,ex,book,mode,basis=CARD):
    source=dict(prices(rows,mode))
    windows=list(envelopes(source,ex,book,basis))
    survivors=[v for v in windows if v['cap']>=1.]
    found=[]
    for window in sorted(survivors,key=lambda v:-v['cap']):
        pick=resolve(rows,source,book,window,basis)
        if pick:
            found.append(pick)
    return dict(series=len(source),windows=len(windows),upper=max((w['cap'] for w in windows),default=None),
                verify=len(survivors),candidates=found)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('folder',type=Path)
    ap.add_argument('out',type=Path)
    ap.add_argument('--code',default='D',choices=list('ABCD'))
    ap.add_argument('--groups',nargs='+',default=s.ab.GROUPS,choices=s.ab.GROUPS)
    args=ap.parse_args()
    results={}
    for group in args.groups:
        rows,ex,book=load(args.folder,args.code,group)
        results[group]={}
        for mode in ('pooled_bound','W'):
            row=screen(rows,ex,book,mode)
            print(group,mode,row['upper'],row['verify'],len(row['candidates']),flush=True)
            results[group][mode]=row
            if mode=='pooled_bound' and not row['candidates']:
                break
        args.out.write_text(json.dumps(results,indent=2,allow_nan=False)+'\n',encoding='utf8')
