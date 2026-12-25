"""One-screen reverse gate for the new ordinary classified family.
Only historical best bids here. A missing second or third is never imputed."""
import argparse
import math
from pathlib import Path
import struct
import next_family as nf
from bisect import bisect_right

C=nf.C
l=nf.cs.l
FOCUS='Spy Tech'
INPUT={'Revolution':(4,'UMP-45 | Wild Child (Field-Tested)'),
       'Recoil':(1,'Sawed-Off | Kiss♥Love (Battle-Scarred)'),
       'Snakebite':(3,'MP9 | Food Chain (Well-Worn)'),
       FOCUS:(2,'M4A1-S | Fatal Glitch (Well-Worn)')}
RATIO={g:v[0] for g,v in INPUT.items()}


def evaluate(ledger,bids,legs):
    """Keep the physical basket, venue and fee path fixed. Missing depth stays missing."""
    if any(v<=0 or not math.isfinite(v) for v in ledger.values()) or abs(sum(legs.values())-1)>1.e-8:
        raise ValueError('bad cash path or weights')
    if any(not (0<q<math.inf) or (j and q>vs[j-1]) for n,vs in bids.items() if n in legs
           for j,q in enumerate(vs[:3])):
        raise ValueError('bad quote ladder')
    cost=C.cost(ledger.values())
    result=[]
    for j in range(3):
        if any(len(bids.get(n,[]))<=j for n in legs):
            result.append(None)
        else:
            result.append(sum(w*bids[n][j] for n,w in legs.items())*C.sell-cost)
    return result


def replay(data,site):
    rows,ex,b=data
    expected={g:[(n,a,h) for n,a,h in ex[g]] for g in INPUT}
    book={n+' (Field-Tested)':b[n+' (Field-Tested)'] for vs in expected.values() for n,a,h in vs}
    items=[]
    venues={}
    for g,(_,name) in INPUT.items():
        for j,(u,v,w,title) in enumerate(rows[g]):
            if title!=name:
                continue
            vendor=site if site!='both' else ('W' if u<=v else 'Market')
            price=u if vendor=='W' else v
            if not math.isfinite(price):
                continue
            key=(name,j)
            venues[key]=vendor
            items.append(l.ro.Row(g,key,price,w))
    # Independent exact allocation. Select lowest pooled ask subject to
    # real wear, then charge actual sites. Also compare each site alone.
    import numpy as np
    from scipy.optimize import LinearConstraint,milp,Bounds
    active,=[(lo,hi) for lo,hi,groups in l.windows(expected,book,1,False) if len(groups)==4]
    lo,hi=active
    target=list(RATIO.values())
    mat=[[int(r.group==g) for r in items] for g in RATIO]+[[r.wear*1e4 for r in items]]
    sol=milp([r.price for r in items],integrality=1,bounds=Bounds(0,1),
             constraints=LinearConstraint(mat,target+[lo*1e5],target+[hi*1e5-1e-5]),
             options={'mip_rel_gap':0.,'time_limit':15.})
    if sol.status==2:
        return None,None
    if sol.status or not np.isfinite(sol.mip_dual_bound) or abs(sol.fun-sol.mip_dual_bound)>1e-5:
        raise ArithmeticError('unresolved')
    picked=[r for r,t in zip(items,sol.x) if t>.5]
    mean=sum(r.wear for r in picked)/10
    group_counts={g:sum(r.group==g for r in picked) for g in RATIO}
    if group_counts!=RATIO or len(set(r.key for r in picked))!=10 or not lo<=mean<hi:
        raise ArithmeticError('allocation')
    legs={}
    for g,cnt in RATIO.items():
        for name,a,h in expected[g]:
            raw=a+mean*(h-a)
            if bisect_right(l.ro.EDGES[1:-1],raw)!=2 or min(abs(raw-x) for x in l.ro.EDGES[1:-1])<l.ro.GUARD-1.e-10:
                raise ArithmeticError('grade mismatch')
            legs[name+' (Field-Tested)']=cnt/(10*len(expected[g]))
    focus=sorted([r for r in picked if r.group==FOCUS],key=lambda r:-r.price)
    pair=sum(r.price for r in focus)
    def ledger(shocks):
        z=nf.Counter()
        for r in picked:
            z[venues[r.key]]+=r.price*shocks.get(r.key,1.)
        return dict(z)
    base=ledger({})
    disc=ledger({r.key:.80 for r in focus})
    if min(disc.values())<5:
        raise ArithmeticError('check minimum')
    base_ranks=evaluate(base,book,legs)
    base_net=base_ranks[0]
    one=evaluate(ledger({focus[0].key:.80}),book,legs)[0]
    ranks=evaluate(disc,book,legs)
    first=ranks[0]
    gross=sum(w*book[t][0] for t,w in legs.items())
    pair_top=sum(book[t+' (Field-Tested)'][0] for t,_,_ in expected[FOCUS])
    limiting={title:prob*book[title][0]*C.sell for title,prob in legs.items()}
    focus_titles=[t+' (Field-Tested)' for t,_,_ in expected[FOCUS]]
    if not all(abs(legs[t]-.1)<1e-9 for t in focus_titles):
        raise ArithmeticError('unexpected weights')
    loss_prob=sum(w for t,w in legs.items() if book[t][0]*C.sell<C.cost(disc.values()))
    gate=nf.ind.reviewloop.gate
    data=dict(posted=base,first_posted=base_net,one_discount=one,discounted=disc,ranks=ranks,
              observed_action=gate(base_ranks),two_discount_simulation=gate(ranks),
              mean=mean,interval=active,gross=gross,pair=pair,other_eight=sum(base.values())-pair,
              pair_even=pair+base_net/C.buy,pair_for_one=pair+(base_net-1)/C.buy,
              critical_pair_bids=pair_top,third_pair_min=pair_top-first/(C.sell*.1),
              second_pair_min=pair_top-(first-1)/(C.sell*.1),third_gross_min=C.cost(disc.values())/C.sell,
              peak=max(limiting.values())/gross/C.sell,
              combined=sum(limiting[t] for t in focus_titles)/gross/C.sell,
              loss_probability=loss_prob,model_all_drop8=first-.08*gross*C.sell,
              model_core_drop10=first-.1*sum(limiting[t] for t in focus_titles),
              model_core_drop15=first-.15*sum(limiting[t] for t in focus_titles))
    sig=tuple(sorted(struct.pack('>f',r.wear) for r in focus))
    return data,sig


def run(folder):
    results={}
    signatures=set()
    for code in 'DABC':
        data=nf.cs.load(folder,code,'Cla_Normal')
        results[code]={}
        for site in ('both','W','Market'):
            z,sig=replay(data,site)
            results[code][site]=z
            if site=='both' and z:
                signatures.add(sig)
        if code=='D':
            rows,ex,book=data
            results['without_spy']=nf.screen(rows,{g:v for g,v in ex.items() if g!=FOCUS},book)
    results['different_ww_pairs']=len(signatures)
    return results


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    args=p.parse_args()
    if args.out.suffix!='.json':
        p.error('separate output required')
    nf.ind.reviewloop.write_json(args.out,run(args.folder))
