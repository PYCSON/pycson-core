"""Inverse search with one or two open slots. Only firm, two-order coverage.
Monetary units are 1/1000 USD. Wear coordinates are normalized within a skin.
"""
from front35 import *
from bisect import bisect_left,bisect_right
from typing import NamedTuple
S=1800*1030000
T=1800*1000000
class Pay(NamedTuple):
    g:int
    depth:int
    peak:int
    tech:int

def cells(t,st,q,guard=500):
    """Outward closed cells for screening. Final selections must pass exact filters."""
    br={F(0),F(10)};cols=[];edge=F(guard,10000);eps=F(1,10000)
    for (tier,c),out in O.items():
        if tier!=t:continue
        if not all(any(len(q.get(name((PFX if st else '')+n,b),()))>=2 for b in BANDS)for n,l,h in out):continue
        cols.append(c)
        for n,lo,hi in out:
            for z in CUT:
                for x in (z+edge,z-edge):br.add(10*(x-lo)/(hi-lo))
            for b in BANDS:
                for u in q.get(name((PFX if st else '')+n,b),()):
                    if f:=u['filters']:
                        for x in [100*F(str(f.get('float_min',0)))+eps,100*F(str(f.get('float_max',1)))-eps]:br.add(10*(x-lo)/(hi-lo))
    br=sorted(v for v in br if 0<=v<=10)
    raw=[]
    for l,h in zip(br,br[1:]):
        r={}
        for c in cols:
            out=list(outputs(t,c,st,(l+h)/20));k=180//len(out)*936341
            if any(abs(v-z)<=edge for n,v in out for z in CUT):continue
            bids=[q.fits(n,v) for n,v in out]
            if min(map(len,bids))<2:continue
            g=[u[1]['price']*k for u in bids]
            r[c]=Pay(sum(g),sum(u[2]['price']*k for u in bids if len(u)>=3),max(g),int(any(isT(n)for n,w in out)))
        if r:raw.append((l,h,r))
    return raw

def safe_budget(g,d,p,goal=0):
    """Largest total spend in mills. Strict for zero, inclusive for a positive floor."""
    return (min(d*392,(4*g-p)*94)-goal*392*T-int(goal==0))//(392*S)
def small(c):return c[4:-11]
def prepare_pool(a,cols):
    xs=sorted((x for x in a.values() if x.col in cols),key=lambda x:(x.price,int(x.asset)))
    den=math.lcm(*(x.w.denominator for x in xs))
    groups=defaultdict(list);p=[];w=[]
    for i,x in enumerate(xs):p.append(x.price);w.append(int(x.w*den));groups[x.col].append(i)
    return xs,w,p,den,{c:tuple(g)for c,g in groups.items()}
def envelopes(gps,p,w,den,deadline=None):
    """At most nine reserved items. For each count and cost keep each wear extreme.
    On a fixed price sublevel, exchange paths through the cheapest choice are connected.
    Each same-series exchange changes summed normalized wear by at most one.
    With a free slot the interval width exceeds one, so an inward crossing is feasible.
    """
    @lru_cache(None)
    def bycol(c,sign):
        buckets=defaultdict(list)
        for i in gps[c]:buckets[p[i]].append((sign*w[i],i))
        # No item with nine cheaper-or-equal and better-or-equal alternatives
        # is needed for an extremal sum of at most nine distinct listings.
        keep=[];xs=[]
        for cost in sorted(buckets):
            for val,i in nsmallest(9,buckets[cost]):
                if len(keep)==9 and val>=keep[-1]:continue
                xs.append(i);insort(keep,val)
                if len(keep)>9:keep.pop()
        dp=[[(0,0,())]]+[[] for _ in range(9)]
        def pareto(d):
            out=[];prev=None
            for price in sorted(d):
                v,ids=d[price]
                if prev is None or v<prev:out.append((price,v,ids));prev=v
            return out
        for idx,i in enumerate(xs):
            if deadline and time.monotonic()>deadline:raise TimeoutError
            for k in range(min(idx+1,9),0,-1):
                row={a:(y,t)for a,y,t in dp[k]}
                for a,y,t in dp[k-1]:
                    cost=a+p[i];v=y+w[i]*sign
                    if cost not in row or row[cost][0]>v:row[cost]=(v,t+(i,))
                dp[k]=pareto(row)
        return dp
    @lru_cache(maxsize=6000)
    def combine(m,sign):
        c,k=m[-1];right=bycol(c,sign)[k]
        if len(m)==1:return right
        d={}
        for a,x,t in combine(m[:-1],sign):
            if deadline and time.monotonic()>deadline:raise TimeoutError
            for b,y,u in right:
                if a+b not in d or d[a+b][0]>x+y:d[a+b]=(x+y,t+u)
        out=[];prev=None
        for cost in sorted(d):
            x,t=d[cost]
            if prev is None or x<prev:out.append((cost,x,t));prev=x
        return out
    def pick(m,lo,hi):
        # Unclipped integer limits are essential to the width argument.
        start=tuple(i for c,k in m for i in gps[c][:k])
        total=sum(w[i]for i in start)
        if lo<=total<=hi:return start
        sign=1 if total>hi else -1
        # No need to form the final Cartesian sum. Both partial envelopes
        # have falling signed wear and rising cost, so walk them in opposite order.
        target=hi if sign==1 else -lo
        A=combine(m[:(len(m)+1)//2],sign)
        B=combine(m[(len(m)+1)//2:],sign) if len(m)>1 else [(0,0,())]
        j=len(B)-1;end=None;cheapest=None
        for cost,v,ids in A:
            if cheapest is not None and cost+B[0][0]>=cheapest:break
            if v+B[j][1]>target:continue
            while j and v+B[j-1][1]<=target:j-=1
            if cheapest is None or cost+B[j][0]<cheapest:
                cheapest=cost+B[j][0];end=ids+B[j][2]
        if end is None:return
        if lo<=sum(w[i] for i in end)<=hi:return end
        assert hi-lo>=den-1
        sel=set(start);s=0
        for c,k in m:
            u=set(start[s:s+k]);v=set(end[s:s+k]);s+=k
            for i,j in zip(sorted(u-v),sorted(v-u)):
                sel.remove(i);sel.add(j)
                total+=w[j]-w[i]
                if lo<=total<=hi:return tuple(sorted(sel))
        raise ArithmeticError('exchange')
    return pick

def inverse(a,b,slots=1,budget=75000,max_cases=250000,seconds=None,only_clean=False,margin=500,share=100,goal=0):
    if slots not in (1,2):raise ValueError('one or two slots')
    q=Quotes(b,1,False);states=[];clock=time.monotonic()
    meta=dict(complete=True,cells=0,cases=0,queries=0,nodes=0,pending=0,edges=0)
    if len(a)<10-slots:return states,meta
    kinds={(x.tier,x.st) for x in a.values()};require(len(kinds)==1,'mixed')
    t,st=next(iter(kinds));grid=cells(t,st,q,margin)
    avail={c for l,h,r in grid for c,v in r.items() if not (v.tech and only_clean)}
    xs,w,p,den,gps=prepare_pool(a,avail)
    if len(xs)<10-slots:return states,meta
    # The cost of any allocation is bounded below by the sum of the cheapest
    # adjusted listings per collection, translated back by the cell boundary.
    lambdas=(0,1,4,10,20,30,40,60,80,100,120,160,200,300,400,600,900,1500,3000,6000,12000,24000,60000,-1,-5,-20,-50,-100,-200,-400,-700,-1500,-3000,-6000,-12000,-30000,-80000)
    pref={c:[[0]+list(accumulate(nsmallest(9,(p[i]*den+k*w[i] for i in ids))))for k in lambdas]for c,ids in gps.items()}
    memo={};steps=[budget];pick=envelopes(gps,p,w,den,clock+seconds if seconds else None)
    def timeout():return steps[0]<=0 or meta['cases']>=max_cases or (seconds and time.monotonic()-clock>seconds)
    def search():
        for l,h,r0 in grid:
            r={c:v for c,v in r0.items()if c in avail}
            keys=sorted(r,key=lambda c:(len(gps.get(c,())),c))
            if sum(len(gps.get(c,()))for c in keys)<10-slots:continue
            meta['cells']+=1
            # Strict interior for physical filter/guard boundaries. At endpoints of a
            # cell the eligible set can only shrink, so upper bounds remain conservative.
            lo=math.floor((l-slots)*den)+1;hi=math.ceil(h*den)-1
            if hi<lo:continue
            adj=[m*(hi if m>=0 else lo) for m in lambdas]
            # For each real count and free slot count, allow the largest return
            # independently in each stress scenario to prune uncompetitive prefixes.
            K=len(keys)
            candidates=[]
            for c in keys:
                y=r[c];options=[]
                for j in range(min(10-slots,len(gps.get(c,())))+1):
                    A=[v[j]for v in pref[c]]if j else [0]*len(adj)
                    for k in range(slots+1):
                        n=j+k;g=y.g*n;d=y.depth*n;peak=y.peak*n
                        v=[d*den-S*u for u in A]+[94*g*den-98*S*u for u in A]
                        options.append((n,j,k,g,d,peak,A,v))
                candidates.append(options)
            # Restrict the suffix to a few strong multipliers, apply all at leaves.
            sel=[0,4,6,9,12,16,19,22,25,27,31,34]
            sel=[i for i in sel if i<len(adj)];sel+= [j+len(adj)for j in sel]
            suffix=[{}for _ in range(K+1)]
            suffix[-1][0,0]=[0]*len(sel)
            for j in reversed(range(K)):
                scores=suffix[j]
                for n,count,k,g,d,peak,A,v in candidates[j]:
                    part=[v[i]for i in sel]
                    for (rr,kk),tail in suffix[j+1].items():
                        if count+rr>10-slots or kk+k>slots:continue
                        ix=rr+count,kk+k
                        if ix in scores:scores[ix]=[max(x,y+z)for x,y,z in zip(scores[ix],part,tail)]
                        else:scores[ix]=[y+z for y,z in zip(part,tail)]
            base=[S*x for x in adj]+[98*S*x for x in adj];base=[base[i]for i in sel]
            minval=(slots*S+goal*T+int(not goal))*den
            valid=[minval*(1 if i<len(adj)else 98)for i in sel]
            stack=[(0,10-slots,slots,0,0,0,(),(),base)]
            while stack:
                if timeout():meta['complete']=False;return
                j,N,M,g,d,peak,m,f,terms=stack.pop()
                if N+M:
                    c=keys[j]
                    for n,cnt,k,G,D,P,A,v in candidates[j]:
                        tail=suffix[j+1].get((N-cnt,M-k))
                        if tail is None:continue
                        if any(x+v[i]+u<z for x,i,u,z in zip(terms,sel,tail,valid)):continue
                        stack.append((j+1,N-cnt,M-k,g+G,d+D,max(peak,P),m+((c,cnt),)if cnt else m,f+(c,)*k,[x+v[i]for x,i in zip(terms,sel)]))
                    continue
                meta['cases']+=1
                if peak*100>share*g:continue
                cap=safe_budget(g,d,peak,goal)-slots
                if cap<=0:continue
                if any(sum(pref[c][i][cnt]for c,cnt in m)-x>cap*den for i,x in enumerate(adj)):continue
                key=(lo,hi,m)
                if key not in memo:
                    meta['queries']+=1;steps[0]-=1
                    memo[key]=pick(m,lo,hi)
                idx=memo[key]
                if idx is None:continue
                price=sum(p[i]for i in idx)
                if price>cap:continue
                cost=sum(w[i]for i in idx);lower=max(F(0),l-F(cost,den));upper=min(F(slots),h-F(cost,den))
                if lower>=upper:meta['edges']+=1;continue
                z=Counter(dict(m));z.update(f)
                states.append(dict(open=sorted(f),low=str(lower),high=str(upper),budget=safe_budget(g,d,peak)-price,
                    goal=safe_budget(g,d,peak,10)-price,share=peak/g,clean=not any(r[c].tech for c in z),
                    lock=[xs[i].asset for i in idx],label=' + '.join(small(c)+' ×'+str(k)for c,k in sorted(z.items()))))
    try:search()
    except TimeoutError:meta["complete"]=False
    meta['nodes']=budget-steps[0]
    return states,meta
def summary(ps):
 return [len(ps),len({p['label']for p in ps}),len([p for p in ps if p['clean']]),len([p for p in ps if p['share']<=.5]),max([p['budget'] for p in ps]or [0])]
