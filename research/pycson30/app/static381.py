"""Upper bounds for an adaptive sequence with one deposit, without replenishment.
A valid result requires a verified nonnegative item price cover and capital floors.
All dollars in Fraction, multiplier bounds rounded outwards on the wear axis.
"""
from functools import lru_cache
from heapq import nsmallest
from reverse38 import CUT, windows, outputs, old, ARAB, F, safe, math
from scarcity381 import verify, single_falak, oracle, Path, parse, Quotes, read, discover
from dataclasses import replace

def vectors(ns,k):
    if len(ns)==1:
        if k<=ns[0]:yield (k,)
        return
    for i in range(min(ns[0],k)+1):
        for tail in vectors(ns[1:],k-i):yield (i,)+tail

def indexed(rows,charges):
    # If w is rounded downward by < 1/W, the sum of 10 loses < 10/W.
    W=10**9;P=100000
    parts={}
    for x in rows:
        parts.setdefault(x.col,[]).append((103*x.price,103*charges.get(x.asset,0),math.floor(x.w*W)))
    @lru_cache(maxsize=12000)
    def first(c,d,inc):
        vals=nsmallest(10,(((p+inc*z)*W+d*w,w) for p,z,w in parts[c]))
        prefix=[(0,0)]
        for a,b in vals:
            p,q=prefix[-1];prefix.append((p+a,q+b))
        return prefix
    def lower(counts,l,h,inc=0):
        lo=math.floor(l*W)-10;hi=math.ceil(h*W)
        def at(d):
            a=b=0
            for c,n in counts.items():
                if n:
                    v,w=first(c,d,inc)[n]
                    a+=v;b+=w
            return a-d*(hi if d>0 else lo),b
        best,t=at(0)
        if not lo<=t<=hi:
            left,right=(0,500*P) if t>hi else (-500*P,0)
            while left<=right:
                d=(left+right)//2
                v,w=at(d)
                best=max(best,v)
                if lo<=w<=hi:break
                if w>hi:left=d+1
                else:right=d-1
        return F(best,P*W)
    return lower

def exit_bound(balance,gains):
    return F(99,100)*(F(985,1000)*(balance+gains)-1)-F(1039,1000)*balance-F(35,100)

def ceilings(pool,q,locked):
    base={i:replace(x,locked=old(x)) for i,x in pool.items() if locked or not old(x)}
    result={}
    for fee in ([0,1100,1750,2300] if locked else [0,1500,1750]):
        z=oracle(base,q,{i:fee for i,x in base.items()if x.col==ARAB})
        if z['upper_usd'] is None:raise ValueError('missing count bound')
        upper=F(str(z['upper_usd']))+F(1,10**7)
        for count in range(11):
            result[count]=min(result.get(count,10**9),upper+F(103*fee*count,100000))
    return result

def envelope(pool,q,charges,locked,next_floor,cover):
    """Either one locked pivot or no pivot. Future consumes disjoint assets.
    Use full order replenishment at the same prices as an optimistic bound.
    """
    loose={i:x for i,x in pool.items() if not old(x)}
    bounds=ceilings(pool,q,locked)
    lower=indexed(list(loose.values()),charges)
    fixed=locked.w if locked else 0
    spend=F(103*locked.price,100000) if locked else 0
    z=F(103*charges.get(locked.asset,0),100000) if locked else 0
    counts={}
    for t in loose.values():counts[t.col]=counts.get(t.col,0)+1
    best=None;live=0;seen=0
    # At an exact breakpoint strict order filters may exclude both neighbours.
    # Include singleton prices for all endpoints of nonempty open intervals.
    # Eligibility is open inside [0,10], so no other isolated eligible points exist.
    cells=list(windows('Cla',False,q,set(counts)))
    denominator=math.lcm(*(x.w.denominator for x in pool.values()))
    for a in sorted({e for l,h,t in cells for e in (l,h)}):
        if (a*denominator).denominator!=1:continue
        live_cols={}
        for c in counts:
            out=list(outputs('Cla',c,False,a/10))
            if any(abs(w-u)<=F(1,20) for _,w in out for u in CUT):continue
            if all(q.quote(n,w) is not None for n,w in out):live_cols[c]=True
        if live_cols:cells.append((a,a,live_cols))
    for l,h,priced in cells:
        if locked and locked.col not in priced:continue
        names=sorted(priced)
        proceeds={c:[F(q.quote(n,w)*9506,10**7) for n,w in outputs('Cla',c,False,(l+h)/20)]for c in names}
        if any(x<12 for vs in proceeds.values()for x in vs):
            raise ValueError('cash-out floor requires extra treatment')
        gross={c:sum(xs)/len(xs)/10 for c,xs in proceeds.items()}
        for v in vectors([counts[c]for c in names],9 if locked else 10):
            ns=dict(zip(names,v));total=ns.copy()
            if locked:total[locked.col]+=1
            if not total.get(ARAB):continue  # separate no-Falak search checked
            seen+=1
            g=sum(gross[c]*n for c,n in total.items())
            cost=spend+lower(ns,l-fixed,h-fixed)
            cost=max(cost,g-bounds[total[ARAB]])
            if cost>=g:continue
            live+=1
            # C >= cost, C+charge >= penalized. Bind reach probability with cost.
            penalized=max(cost+z,spend+z+lower(ns,l-fixed,h-fixed,1))
            one=g-cost
            both=cover+min(0,g-penalized)
            # Verified cover implies the true total is <= B+g-C-charge.
            # Use only realizable tiers. An empty set is harmless.
            payouts=[(x,F(n,10*len(proceeds[c]))) for c,n in total.items() if n for x in proceeds[c]]
            for k in {cost}|{cost+next_floor-y for y,_ in payouts if y<next_floor}:
                pr=sum(p for y,p in payouts if y+k-cost>=next_floor)
                # Even one additional contract requires >=7 days. Stopping is allowed.
                entry=F(1039,1000)*k+F(35,100)
                single=exit_bound(k,min(cover,one))
                more=exit_bound(k,both)-entry*F(7,7300)
                ub=single+pr*max(0,more-single)-entry*F(7,3650)
                if best is None or ub>best[0]:
                    best=(ub,total,float(k),float(pr),float(one),float(both),float(cost))
    return dict(cells=seen,possible=live,bound=float(best[0]) if best else None,witness=best[1:] if best else None)

def static(pool,q,charges):
    originals=[x for x in pool.values() if old(x)]
    if q.rank!=1 or len(originals)!=1 or any(x.tier!='Cla' or x.st or x.locked for x in pool.values()):raise ValueError('sample outside scope')
    if set(x.col for x in pool.values() if old(x))!={ARAB}:raise ValueError('pivot collection')
    pivot=originals[0];a={i:x for i,x in pool.items() if not old(x)}
    c={i:v for i,v in charges.items() if i in a}
    if verify(pool,q,charges) is None or verify(a,q,c) is None:raise ValueError('unverified cover')
    b=F(103*sum(charges.values()),100000);small=F(103*sum(c.values()),100000)
    count,one=single_falak(a,q)
    if one>=0:raise ValueError('a single substitute Falak can suffice')
    if any(not safe(x,'line') and x.col!=ARAB for x in pool.values()):raise ValueError('wrong collection')
    def need(p,n):
        first=nsmallest(n,(x.price for x in p.values() if not safe(x,'line')))
        rest=nsmallest(10-n,(x.price for x in p.values()))
        return F(103*sum(first+rest),100000) # allow duplicates to relax
    k0=need(pool,1);k1=need(a,2)
    if k0<5 or k1<5:raise ValueError("funding minimum")
    return dict(tested=count,one=one,k0=float(k0),k1=float(k1),all_cover=float(b),one_cover=float(small),
                no_original=float(exit_bound(k1,small)),
                original_first=envelope(pool,q,charges,pivot,k1,b),
                deferred=envelope(pool,q,charges,None,k0,b))

if __name__=='__main__':
    import sys,json
    d=read(Path(sys.argv[1]));s=d['samples'][-1]
    pool={i:x for i,x in parse(s).items() if safe(x,'all')}
    q=Quotes(s['books'],1,False)
    costs=read(Path(sys.argv[2]))['prices'] if len(sys.argv)>2 else discover(pool,q)['prices']
    print(json.dumps(static(pool,q,costs),indent=2))
