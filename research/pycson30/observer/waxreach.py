"""Falsification only for two nested, paired-head label policies.
No buyer attribution, allocation, re-lock, or profit signal.
"""
from fractions import Fraction as F
from itertools import pairwise
from collections import Counter
import math,time
import waxby,ten
from verify import check

def paired(first,second):
    # Values are capture-local ordinals. No join between capture pairs.
    a,b=map(waxby.parse,(first,second))
    pa,pb=({r[1]:r[8] for r in rows} for rows in (first,second))
    out=[]
    for k,v in a.items():
        w=b.get(k)
        if w is None:continue
        i,u,e,tag,_,span,allow,interval=v
        if (i,u)!=(w[0],w[1]):raise ValueError('binding conflict')
        if (e,tag)!=w[2:4] and not tag==w[3]=='uuid':continue
        if (span,allow)!=w[5:7]:continue
        out.append((i,u,e,tag,interval,min(pa[k],pb[k])))
    return out

def prices(rows,x):
    # A reused label needs two distinct orders, each individually present
    # in BOTH reads, eligible at this particular mean, matching exact text.
    active=[r for r in rows if r[4][0]<=x<r[4][1]]
    count=Counter((u,e) for i,u,e,t,_,p in active if t!='uuid')
    both=[[{} for i in range(4)] for mode in range(2)]
    for i,u,e,t,_,p in active:
        for mode,books in enumerate(both):
            if mode and t!='uuid' and count[u,e]<2:continue
            books[i][u]=max(books[i].get(u,0),p)
    return [[sorted(b.values(),reverse=True) for b in books] for books in both]

def limits(cases,sale):
    import waxscan as s
    # Within a band and mix, lower cost improves every threshold.
    # Ignore concentration and downstream survival only to rule OUT.
    stage=[];third=[];fourth=[];strict=[];stress=[]
    for g,cost,b in cases:
        spend=s.purchase_cost(cost)
        weights=[g,g,10-g,10-g]
        net=[sum(w*s.cash(y[j],sale) for w,y in zip(weights,b))/20-spend for j in (2,3,4)]
        a,d,c=net
        stage.append(d>=-1)
        third.append(d)
        fourth.append(c-spend/100)
        def meets(z):return a-z>=1 and d-z>0 and c-z>=0
        strict.append(meets(0))
        stress.append(meets(spend/100))
    def negative_only(values):
        top=max(values)
        return math.ceil(top*10**6)/10**6 if top<0 else None
    return dict(sale_pct=sale,stage_excluded=not any(stage),strict_excluded=not any(strict),
                stress_excluded=not any(stress),third_negative_ceiling_usd=negative_only(third),
                stressed_fourth_negative_ceiling_usd=negative_only(fourth))

def audit(pool,first,second,x,budget=.25):
    import waxscan as s
    result=dict(exclusion_only=True,verified_buyers_added=0,scope='pair_only_initial_material_superset')
    if any(len(r)!=9 for page in (first,second) for r in page):
        return dict(result,status='price_not_recorded')
    try:
        deadline=time.perf_counter()+budget
        rows=paired(first,second)
        ends=sorted({*s.BASE,*(y for row in rows for y in row[4])})
        samples=[[],[]]
        finder=ten.Finder(pool)
        for lo,hi in pairwise(ends):
            books=prices(rows,lo)
            if min(map(len,books[0]))<5:continue
            for g in range(1,10):
                if time.perf_counter()>deadline:raise ten.Incomplete()
                picked=finder.minimum(g,lo,hi,deadline,require_new=True)
                if not picked:continue
                for b,cases in zip(books,samples):
                    if min(map(len,b))>=5:cases.append((g,sum(l.cost for l in picked),b))
        def summarize(cases,b):
            r=dict(at_first_witness_label_counts=list(map(len,b)),band_mix_count=len(cases))
            if not cases:return dict(r,status='no_covered_ten')
            return dict(r,status='upper_only',fee6=limits(cases,6),fee2=limits(cases,2))
        a,b=map(summarize,samples,prices(rows,x))
        if time.perf_counter()>deadline:raise ten.Incomplete()
        return dict(result,status='complete',all_labels=a,reused_only=b)
    except ten.Incomplete:return dict(result,status='timeout_unknown')
    except (ValueError,TypeError,KeyError,IndexError,ArithmeticError,AssertionError):
        return dict(result,status='invalid_unknown')
