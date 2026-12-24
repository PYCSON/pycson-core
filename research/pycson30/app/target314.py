"""Portable, bounded search for a specified collection count and mixed wear profile."""
from collections import Counter, defaultdict
from itertools import combinations
from math import inf, isfinite
import struct

import core314 as c
from routes314 import PROFILES

EDGES=(0.,.07,.15,.38,.45,1.)
GRADES=('Factory New','Minimal Wear','Field-Tested','Well-Worn','Battle-Scarred')
GUARD=.0005
LIMIT=180000


def limits(profile):
    lo,hi=0.,1.
    for _,a,b,k in profile['outputs'].values():
        if k:
            lo=max(lo,(EDGES[k]+GUARD-a)/(b-a))
        if k<4:
            hi=min(hi,(EDGES[k+1]-GUARD-a)/(b-a))
    c.check(0<=lo<hi<=1)
    return lo,hi


def material(profile,name,w,site,usd):
    group,a,b=profile['inputs'][name]
    c.check(c.real(w,0,1) and c.real(usd,.01,100000) and site in ('W','Market'))
    base,end=name.rsplit(' (',1)
    k=GRADES.index(end[:-1])
    binary=struct.pack('>f',w)
    w=struct.unpack('>f',binary)[0]
    c.check(EDGES[k]<=w and (w<EDGES[k+1] or k==4) and a-1e-7<=w<=b+1e-7)
    return group,base+'#'+binary.hex(),site,usd,min(1.,max(0.,(w-a)/(b-a))),name


def cost(rows,extra):
    paid=Counter()
    for _,_,site,p,*_ in rows:
        paid[site]+=p
    return .99+extra+sum(c.SITE+c.BUY*p+c.RESIDUAL*max(0.,5-1.03*p) for p in paid.values())


def plan(rows,allocation,lo,hi,extra=0,budget=LIMIT):
    """Fixed mix. Linear wear penalties produce lower bounds, not accepted prices.
    Each subset of active platforms has its own fee and exact residual on leaves.
    """
    c.check(sum(allocation.values())==10 and all(1<=n<=6 for n in allocation.values()))
    c.check(c.real(extra,0,10000) and 0<=lo<hi<=1)
    by={}
    for row in rows:
        g,key,site,p,w,*_=row
        if g not in allocation:
            continue
        c.check(site in ('W','Market') and c.real(p,0,100000) and c.real(w,0,1))
        # Keep discount and regular quotas separate until the distinct-key check.
        if (g,key,site) not in by or p<by[g,key,site][3]:
            by[g,key,site]=row
    best=inf
    chosen=None
    work=budget
    complete=True
    for sites in [('W',),('Market',),('W','Market')]:
        source=defaultdict(list)
        for x in by.values():
            if x[2] in sites:
                source[x[0]].append(x)
        if any(len({x[1] for x in source[g]})<k for g,k in allocation.items()):
            continue
        if not all(any(x[2]==s for x in by.values()) for s in sites):
            continue
        fixed=.99+extra+len(sites)*c.SITE
        dual=-inf
        # At positive slope subtract t * upper; at negative slope subtract t * lower.
        # Repeated keys only relax the bound. The final ten must be distinct.
        left,right=-1000.,1000.
        for j in range(30):
            t=(left+right)/2
            ranked=[]
            base=fixed-10*t*(hi if t>=0 else lo)
            estimate=base
            mean=0.
            for g,k in allocation.items():
                line=sorted((c.BUY*x[3]+t*x[4],x) for x in source[g])
                estimate+=sum(v for v,x in line[:k])
                mean+=sum(x[4] for v,x in line[:k])/10
                ranked.append((k,line))
            if estimate>dual:
                dual=estimate
                lists=ranked
                fixed_part=base
            if lo<=mean<hi:
                seed=tuple(x for count,line in ranked for _,x in line[:count])
                if len({x[1] for x in seed})==10 and cost(seed,extra)<best:
                    best,chosen=cost(seed,extra),seed
                if t==0:
                    break
            if mean>(hi if t>0 else lo):
                left=t
            else:
                right=t
        if dual>best+1e-8:
            continue
        # Seed with one-for-one replacements at the supporting slope.
        # No pruning follows from a seed unless its actual cost and wear are valid.
        trial=[x for count,line in lists for _,x in line[:count]]
        for i,old in enumerate(trial):
            keep=trial[:i]+trial[i+1:]
            ids={x[1] for x in keep}
            if len(ids)!=9:
                continue
            for x in source[old[0]]:
                if x[1] in ids:
                    continue
                witness=keep+[x]
                if lo<=sum(r[4] for r in witness)/10<hi:
                    amount=cost(witness,extra)
                    if amount<best:
                        chosen,best=tuple(witness),amount
        if dual>=best-1e-10:
            continue
        lists.sort(key=lambda z:len(z[1]))
        # Suffix extrema prune prefixes that cannot land in the wear band.
        extrema=[]
        for count,line in lists:
            small,big=[],[]
            suffix=[None]*(len(line)+1)
            for pos in range(len(line)-1,-1,-1):
                w=line[pos][1][4]
                small=sorted(small+[w])[:count]
                big=sorted(big+[w],reverse=True)[:count]
                suffix[pos]=[(sum(small[:n]),sum(big[:n])) for n in range(count+1)]
            extrema.append(suffix)
        lower_tail=[0.]*(len(lists)+1)
        upper_tail=[0.]*(len(lists)+1)
        for j in range(len(lists)-1,-1,-1):
            wmin,wmax=extrema[j][0][lists[j][0]]
            lower_tail[j]=lower_tail[j+1]+wmin
            upper_tail[j]=upper_tail[j+1]+wmax
        tails=[0.]*(len(lists)+1)
        for j in range(len(lists)-1,-1,-1):
            n,line=lists[j]
            tails[j]=tails[j+1]+sum(x[0] for x in line[:n])
        keys=set()
        picked=[]

        def visit(group,index,need,amount,wear):
            nonlocal best,chosen,work
            if need==0:
                group+=1
                if group==len(lists):
                    if lo<=wear/10<hi and len({x[2] for x in picked})==len(sites):
                        value=cost(picked,extra)
                        if value<best:
                            best,chosen=value,tuple(picked)
                    return
                need,index=lists[group][0],0
            line=lists[group][1]
            for i in range(index,len(line)-need+1):
                work-=1
                if work<0:
                    raise c.Exhausted
                least,most=extrema[group][i][need]
                if (wear+least+lower_tail[group+1]>10*hi+1e-9 or
                        wear+most+upper_tail[group+1]<10*lo-1e-9):
                    break
                lower=amount+sum(x[0] for x in line[i:i+need])+tails[group+1]
                if lower>best-1e-10:
                    break
                delta,x=line[i]
                if x[1] in keys or (wear+x[4])/10>=hi:
                    continue
                keys.add(x[1])
                picked.append(x)
                visit(group,i+1,need-1,amount+delta,wear+x[4])
                picked.pop()
                keys.remove(x[1])
        try:
            visit(0,0,lists[0][0],fixed_part,0.)
        except c.Exhausted:
            complete=False
            break
    return dict(cost=best if chosen else None,complete=complete,visits=budget-work,chosen=chosen)


def mark(profile,picked,books,extra=0):
    """Evaluate actual ranks separately. Missing depth stays null."""
    counts=Counter(x[0] for x in picked)
    c.check(counts==profile['allocation'] and len({x[1] for x in picked})==10)
    mean=sum(x[4] for x in picked)/10
    lo,hi=limits(profile)
    c.check(lo<=mean<hi)
    size=Counter(x[0] for x in profile['outputs'].values())
    prob={name:counts[g]/10/size[g] for name,(g,a,b,k) in profile['outputs'].items()}
    c.check(abs(sum(prob.values())-1)<1e-9)
    for name,(g,a,b,k) in profile['outputs'].items():
        c.check(EDGES[k]<=a+mean*(b-a)<EDGES[k+1])
        ladder=books.get(name,[])
        c.check(0<=len(ladder)<=3 and all(c.real(x,.001,1e6) for x in ladder)
                and list(ladder)==sorted(ladder,reverse=True))
    amount=cost(picked,extra)
    nets=[]
    for rank in range(3):
        if any(len(books.get(n,()))<=rank for n in prob):
            nets.append(None)
        else:
            nets.append(sum(books[n][rank]*p*c.SELL for n,p in prob.items())-amount)
    info=dict(mean=mean,cost=amount,net=nets,passed=False,
              missing=[n for n in prob if len(books.get(n,()))<3])
    if nets[2] is None:
        return info
    cash={n:books[n][2]*c.SELL for n in prob}
    peak=max(cash[n]*p for n,p in prob.items())/(nets[2]+amount)
    floor=min(books[n][2]*.9506*.98 for n in prob)
    info.update(peak=peak,minimum=floor,loss=sum(p for n,p in prob.items() if cash[n]<amount),
                passed=nets[1]>=1 and nets[2]>0 and peak<=.45 and floor>=12)
    return info


def stress(picked,extra):
    """Best savings when one or two chosen items are discounted. No imaginary fills."""
    return {str(k):cost(picked,extra)-min(
        cost([x[:3]+(x[3]*.5,)+x[4:] if j in idx else x for j,x in enumerate(picked)],extra)
        for idx in combinations(range(10),k)) for k in (1,2)}
