"""Two four-title responses, priced separately. Only negative conclusions."""
import math,time
from collections import Counter
from itertools import pairwise
from fractions import Fraction as F
import ten
from verify import check

def price_view(page):
    import waxscan as s
    gross=page['gross']
    check(len(gross)==page['pages'][0][2] and 0<len(gross)<=100)
    residual=[Counter() for _ in range(4)]
    prev=10**9
    for i,p in gross:
        check(type(i)is int and 0<=i<4 and type(p)is int and 0<p<=prev and p<10**9)
        residual[i][p]+=1
        prev=p
    for i,c in enumerate(residual):check(sum(c.values())==page['raw'][i].get('raw',0))
    prepared=s.prepare(page['rows'])
    for i,_,_,p,*rest in prepared:
        check(residual[i][p]>0)
        residual[i][p]-=1
    # An unclassified order can only increase a price-rank ceiling. Never
    # convert residuals or a censored page tail into accounts.
    uncertain=[list(c.elements()) for c in residual]
    def rank(x):
        out=[]
        for i,b in enumerate(s.ladder(prepared,x)):
            prices=[v[0] for v in b]+uncertain[i]
            if len(gross)==100:prices.extend([prev]*5)
            if len(prices)<5:return None
            out.append(sorted(prices,reverse=True)[2:5])
        return out
    return prepared,rank

def summary(cases,sale):
    import waxscan as s
    factor=s.cash(1,sale)-s.cash(0,sale)
    fixed=s.cash(0,sale)
    # Each page must meet all three thresholds on the SAME mix and wear.
    # No componentwise min across products, no substitution after the read.
    possible=[[False]*3 for _ in range(3)]
    best=None
    for g,cost,pages in cases:
        spend=s.purchase_cost(cost)
        masks=[]
        fourth=[]
        for j,prices in enumerate(pages):
            if prices is None:
                masks.append([False]*3)
                continue
            weights=(g,g,10-g,10-g)
            a,b,c=[F(sum(w*r[k] for w,r in zip(weights,prices)),20)*factor+fixed-spend for k in range(3)]
            def line(z):return a-z>=1 and b-z>0 and c-z>=0
            flags=[b>=-1,line(0),line(spend/100)]
            masks.append(flags)
            fourth.append(c-spend/100)
            possible[j]=[x or y for x,y in zip(possible[j],flags)]
        possible[2]=[p or (a and b) for p,a,b in zip(possible[2],*masks)]
        if len(fourth)==2:best=min(fourth) if best is None else max(best,min(fourth))
    return dict(sale_pct=sale,separate_stress_excluded=[not p[2] for p in possible[:2]],
          joint_stage_excluded=not possible[2][0],joint_strict_excluded=not possible[2][1],
          joint_stress_excluded=not possible[2][2],
          negative_worst_read_fourth_upper_usd=math.ceil(best*10**6)/10**6 if best is not None and best<0 else None)

def audit(pair,pool,picked,budget=.30):
    import waxscan as s
    result=dict(exclusion_only=True,added_buyers=0,uses_singleton_prices=False)
    if not pair:return dict(result,status='not_recorded')
    try:
        deadline=time.perf_counter()+budget
        left,right=map(price_view,pair)
        binding={}
        for view in (left,right):
            for i,k,u,*rest in view[0]:check(binding.setdefault(k,(i,u))==(i,u))
        def prices(x):return [v[1](x) for v in (left,right)]
        def one(lots,cur):
            return sum(r.family==0 for r in lots),sum(r.cost for r in lots),cur
        check(len(picked)==10 and sum(r.stable for r in picked) in (8,9))
        x=sum(r.wear for r in picked)/10
        held=[one(picked,prices(x))]
        ends=sorted({*s.BASE,*(y for v in (left,right) for row in v[0] for y in row[4])})
        finder=ten.Finder(pool)
        cases=[]
        for lo,hi in pairwise(ends):
            cur=prices(lo)
            for g in range(1,10):
                if time.perf_counter()>deadline:raise ten.Incomplete()
                lots=finder.minimum(g,lo,hi,deadline,require_new=True)
                if lots:cases.append(one(lots,cur))
        check(cases)
        def fees(seq):return {f'fee{f}':summary(seq,f) for f in (6,2)}
        fixed=fees(held)
        upper=fees(cases)
        if time.perf_counter()>deadline:raise ten.Incomplete()
        return dict(result,status='complete',fixed_witness=fixed,all_initial_mixes=upper,
               band_mixes=len(cases),rows_per_read=[p['pages'][0][2] for p in pair])
    except ten.Incomplete:return dict(result,status='timeout_unknown')
    except (s.Skip,ValueError,TypeError,IndexError,KeyError,ArithmeticError,AssertionError):
        return dict(result,status='invalid_unknown')
