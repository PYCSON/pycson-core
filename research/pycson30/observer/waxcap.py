"""Negative certificates for ONE ordered Waxpeer first response. No network.
Unobserved or unqualified orders never enter a book or create buyer aliases.
"""
from collections import Counter
from fractions import Fraction as F
from itertools import accumulate
import math,time
import ten, waxscan as s
from verify import check

def ceiling(front):
    page,accepted,raw=front
    check(type(page) is list and len(page)==100 and len(raw)==4)
    gross=[[] for _ in range(4)]
    last=10**9-1
    for i,p in page:
        check(type(i) is int and 0<=i<4 and type(p) is int and 0<p<=last)
        gross[i].append(p)
        last=p
    check(last<10**9 and all(len(b)==raw[i].get('raw',0) for i,b in enumerate(gross)))
    visible=s.prepare(accepted)
    rest=[Counter(b) for b in gross]
    for i,k,u,p,*_ in visible:
        check(rest[i][p]>0)
        rest[i][p]-=1
    # Unresolved includes high anonymous, self and rejected rows. We deliberately
    # relax them to a price ceiling, NOT a count of extra independent buyers.
    peak=[max(rest[i].elements(),default=0) for i in range(4)]
    def upper(book):
        result=[]
        for i,b in enumerate(book):
            # Every missing order costs <= last. Any rank also cannot
            # exceed its raw price rank before filtering or deduplication.
            values=[]
            for j in (2,3,4):
                raw_max=gross[i][j] if j<len(gross[i]) else last
                known=b[j][0] if j<len(b) else 0
                values.append(min(raw_max,max(known,peak[i],last)))
            result.append(values)
        return result
    return visible,upper,dict(price100_mills=last,unresolved_peak_mills=peak)

def coarse_costs(lots):
    # Optimistic per-family floors. Ignore bucket conflicts and wear only in
    # this fallback; exact-search timeout must never give a partial maximum.
    sums={(i,fresh):list(accumulate(sorted(x.cost for x in lots
          if x.family==i and (not x.stable)==fresh)[:10],initial=0))
          for i in (0,1) for fresh in (False,True)}
    floors={}
    for g in range(1,10):
        for extra in (1,2):
            for a in range(extra+1):
                parts=[(0,True,a),(1,True,extra-a),(0,False,g-a),(1,False,10-g-extra+a)]
                if all(0<=k<len(sums[i,f]) for i,f,k in parts):
                    cost=sum(sums[i,f][k] for i,f,k in parts)
                    floors[g]=min(floors.get(g,cost),cost)
    return floors

def scenarios(lots,locked,visible,upper,budget):
    if locked is not None:
        check(len(locked)==10 and sum(r.stable for r in locked) in (8,9))
        x=sum(r.wear for r in locked)/10
        check(s.BASE[0]<=x<s.BASE[1])
        book=s.ladder(visible,x)
        return 'fixed_ten',[(sum(r.family==0 for r in locked),sum(r.cost for r in locked),
                             upper(book),list(map(len,book)),str(x),None)]
    floors=coarse_costs(lots)
    if not floors:return 'no_support',[]
    deadline=time.perf_counter()+budget
    bands=s.segments(visible)
    try:
        if budget<=0:raise ten.Incomplete()
        search=ten.Finder(lots)
        result=[]
        for lo,hi,b in bands:
            prices=upper(b)
            for g in floors:
                if time.perf_counter()>=deadline:raise ten.Incomplete()
                ten_lots=search.minimum(g,lo,hi,deadline,require_new=True)
                if ten_lots:
                    result.append((g,sum(x.cost for x in ten_lots),prices,list(map(len,b)),str(lo),str(hi)))
        return 'all_guarded_bands',result
    except ten.Incomplete:
        # Componentwise maxima over ALL guarded bands, never only those visited.
        peak=[[0]*3 for _ in range(4)]
        for lo,hi,b in bands:
            for i,row in enumerate(upper(b)):
                peak[i]=list(map(max,peak[i],row))
        return 'relaxed_all_bands',[(g,cost,peak,None,None,None) for g,cost in floors.items()]

def max_net(cases,sale):
    # The expected-value components are monotone. Concentration is not.
    # Relax ALL secondary gates here; no approval can come from an upper bound.
    gross=[]
    for g,cost,prices,counts,lo,hi in cases:
        weights=[g,g,10-g,10-g]
        spend=s.purchase_cost(cost)
        gross.append([sum(w*row[j] for w,row in zip(weights,prices)) for j in range(3)]+[spend])
    best=[None]*6
    witness=None
    multiplier=s.cash(1,sale)-s.cash(0,sale)
    fixed=s.cash(0,sale)
    for index,(a,b,c,cost) in enumerate(gross):
        net=[F(y,20)*multiplier+fixed-cost for y in (a,b,c)]
        for j,x in enumerate(net+[x-cost/100 for x in net]):
            if best[j] is None or x>best[j]:
                best[j]=x
                if j==5:witness=cases[index]
    g,cost,prices,counts,lo,hi=witness
    def misses(z):return z[0]<1 or z[1]<=0 or z[2]<0
    def up(z):return [math.ceil(x*10**6)/10**6 for x in z]
    return dict(sale_pct=sale,base_upper234=up(best[:3]),stress_upper234=up(best[3:]),
                stage_excluded=best[1]<-1,strict_excluded=misses(best[:3]),
                stressed_strict_excluded=misses(best[3:]),fourth_stress_excluded=best[5]<0,
                fourth_bound_inputs=dict(gallery=g,face_floor_mills=cost,
                  fifth_cap_mills=[r[2] for r in prices],known_depth=counts,lo=lo,hi=hi))

def audit(front,locked,load_pool,budget=.22):
    if front[0] is None:return dict(status='no_raw_price_evidence')
    visible,upper,meta=ceiling(front)
    mode,cases=scenarios(load_pool() if locked is None else None,locked,visible,upper,budget)
    meta.update(mode=mode,band_mix_count=len(cases))
    if not cases:return dict(meta,status='no_material_solution')
    plain=max_net(cases,6)
    mobile=max_net(cases,2)
    return dict(meta,status='negative_bound_only',no_app=plain,with_app=mobile,
                fourth_excluded_both=plain['fourth_stress_excluded'] and mobile['fourth_stress_excluded'])
