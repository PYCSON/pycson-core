"""PYCSON 2.6 / sweep + supporting lines · Offline, USD mills. Python 3.10+ stdlib. No market orders."""
import argparse, csv, hashlib, json, math, re, time
from pathlib import Path
from datetime import datetime, timezone
from fractions import Fraction as F
from collections import Counter, defaultdict
from dataclasses import dataclass, asdict
from heapq import nlargest,nsmallest
from itertools import accumulate

ROOT=Path(__file__).resolve().parent
SCHEMA=json.loads((ROOT/'schema.json').read_text('utf8'))
bounds=json.loads((ROOT/'limits.json').read_text('utf8'))
for tier,col,ins0,outs0 in SCHEMA:
    for part in ins0+outs0:
        part[1:]=[F(str(v)) for v in part[1:]]
        if part[0] in bounds:
            part[1:]=[100*F(str(x)) for x in bounds[part[0]][2:]]
I={}; O={}; BANDS=['Factory New','Minimal Wear','Field-Tested','Well-Worn','Battle-Scarred']
CUT=[7,15,38,45]
for t,c,ins,outs in SCHEMA:
    assert 180%len(outs)==0
    O[t,c]=outs
    for n,l,h in ins:
        assert n not in I and 0<=l<h<=100
        I[n]=(t,c,l,h)
PFX='StatTrak™ '
# One objective tick = 1 / 1800000000000 USD. 180 divisible by every pool size.
D=1800*1000000
Y=D*1000
def require(ok,msg):
    if not ok: raise ValueError(msg)
def stamp(s):
    v=datetime.fromisoformat(s.replace('Z','+00:00'))
    require(v.tzinfo is not None,'timestamp needs UTC offset')
    return v
def ident(s):
    s=str(s)
    require(re.fullmatch(r'[1-9][0-9]{0,23}',s),'expected positive decimal ID, got '+s[:25])
    return s
def decimal(s):
    s=str(s)
    require(re.fullmatch(r'(?:[0-9]{1,10}(?:\.[0-9]{1,42})?|\.[0-9]{1,42})',s),'invalid decimal '+s[:30])
    return F(s)
def cents(v):
    a=decimal(v)*100
    require(a.denominator==1,'price must be exact to cents')
    return int(a)
def band(pct):
    return BANDS[sum(pct>=b for b in CUT)]
def name(n,b):
    return f'{n} ({b})'
def unpack(full):
    m=re.fullmatch(r'(.+) \(([^()]*)\)',full)
    require(m is not None and m[2] in BANDS,'use English market_hash_name with exterior: '+full)
    st=m[1].startswith(PFX)
    n=m[1].removeprefix(PFX)
    require(n in I,'not supported in this schema: '+n)
    return n,st,m[2]
@dataclass(frozen=True)
class Item:
    platform:str; listing:str; asset:str; full:str; raw:str; price:int; locked:bool
    tier:str; col:str; st:bool; w:F
def item(platform,listing,asset,full,raw,price,locked=False):
    n,st,b=unpack(full); t,c,l,h=I[n]
    f=decimal(raw)*100
    require(l<=f<=h and band(f)==b,'float conflicts with skin range or exterior: '+full)
    require(platform in ('waxpeer','manual') and price>0,'source or price invalid')
    return Item(platform,ident(listing),ident(asset),full,str(raw),price,locked,t,c,st,(f-l)/(h-l))
def coalesce(rows):
    seen={}; assets={}
    for r in rows:
        k=r.platform,r.listing
        require(k not in seen or seen[k]==r,'conflicting listing '+str(k))
        seen[k]=r
        old=assets.get(r.asset)
        if old:
            require((old.full,old.w)==(r.full,r.w),'conflicting asset '+r.asset)
            require(not ((old.locked or r.locked) and old!=r),'ambiguous locked asset '+r.asset)
            if (old.price,old.platform,old.listing)<=(r.price,r.platform,r.listing): continue
        assets[r.asset]=r
    return sorted(assets.values(),key=lambda a:int(a.asset))
def outputs(t,c,st,a):
    for n,l,h in O[t,c]:
        v=l+(h-l)*a
        yield name((PFX if st else '')+n,band(v)),v
def details(rows,q,up,down,fee):
    a=sum(x.w for x in rows)/10; count=Counter(x.col for x in rows)
    cost=sum(x.price for x in rows)*(1000000+up)*1800+fee*D
    probs=[]; win=ev=0; low=None
    t,st=rows[0].tier,rows[0].st
    for c,k in sorted(count.items()):
        weight=180*k//len(O[t,c])
        for n,v in outputs(t,c,st,a):
            net=q[n]*(1000000-down)*1800
            p=net-cost
            win+=weight if p>0 else 0
            ev+=p*weight//1800
            low=p if low is None else min(low,p)
            probs.append(dict(output=n,probability=str(F(weight,1800)),wear=float(v/100),pnl_usd=p/Y))
    return dict(total_cost_usd=cost/Y,ev_usd=ev/Y,ev_ticks=ev,worst_usd=low/Y,
                normalized_mean=float(a),win_probability=win/1800,
                inputs=[dict(source=x.platform,listing=x.listing,asset=x.asset,skin=x.full,
                             wear=x.raw,buyer_usd=x.price/1000,locked=x.locked) for x in rows],
                outcomes=probs)
def solve(rows,q,up=30000,down=63659,fee=0,cap=None,loss=None,nodes=150000,guard=1,regional_limit=None,recover=0,positive=False,branch_at=90,windows=None,series_bounds=None):
    """One ten-item contract. up/down in ppm, prices in thousandths of a dollar, guard in ppm of output float.
    Exact optimality only over fully quoted, guarded input set. A node limit returns a bound.
    """
    require(0<=up<=1000000 and 0<=down<=1000000 and 0<=guard<=1000 and nodes>=0 and fee>=0,'invalid settings')
    require(0<=recover<=10000 and not (recover and (loss is not None or any(r.locked for r in rows))),'risk restriction')
    if series_bounds is not None:require(positive and windows is not None and not any(x.locked for x in rows),"bounds mode")
    rows=coalesce(rows)
    require(len({(x.tier,x.st) for x in rows})==1,'supply exactly one tier and ST class per run')
    fixed=[i for i,x in enumerate(rows) if x.locked]
    free=[i for i,x in enumerate(rows) if not x.locked]
    k=10-len(fixed)
    require(0<=k<=len(free),'insufficient unique assets or too many locks')
    t,st=rows[0].tier,rows[0].st
    den=math.lcm(*(x.w.denominator for x in rows))
    w=[int(x.w*den) for x in rows]
    price=[x.price*(1000000+up)*1800 for x in rows]
    groups=defaultdict(list)
    for i in free: groups[rows[i].col].append(i)
    cols=set(x.col for x in rows); required=set(rows[i].col for i in fixed)
    const=sum(price[i] for i in fixed)+fee*D
    fsum=sum(w[i] for i in fixed); sw=sorted(w[i] for i in free)
    lo=fsum+sum(sw[:k]); hi=fsum+sum(sw[len(sw)-k:])
    breaks={lo,hi+1}; changes=defaultdict(set);changes[lo]=cols
    # All sums are integers on the common lattice. Half-open intervals.
    for c in cols:
        for n,l,h in O[t,c]:
            require(h>l,'constant wear not supported')
            for b in CUT:
                d=F(10*den,h-l); eps=F(guard,10000)
                for z in ([math.ceil(d*(b-l-eps)),math.floor(d*(b-l+eps))+1] if guard else [math.ceil(d*(b-l))]):
                    if lo<z<=hi: breaks.add(z);changes[z].add(c)
    for c in cols:
        for n,l,h in O[t,c]:
            for bandname in BANDS:
                key=name((PFX if st else '')+n,bandname)
                if key not in q:continue
                for o in q[key]:
                    filt=o['filters']
                    if not filt:continue
                    d=F(10*den,h-l)
                    low=F(str(filt.get('float_min',0)))*100+F(1,10000)
                    high=F(str(filt.get('float_max',1)))*100-F(1,10000)
                    for z in [math.floor(d*(low-l))+1,math.ceil(d*(high-l))]:
                        if lo<z<=hi:breaks.add(z);changes[z].add(c)
    cut=sorted(breaks); missing=set(); guarded=0; regions=[]
    allowed=cap*D if cap is not None else 10**45
    floorloss=loss*D if loss is not None else 10**45
    for g in groups.values():g.sort(key=price.__getitem__)
    first={c:sorted(v,key=lambda i:price[i])[:10] for c,v in groups.items()}
    # Within one collection a row dominated by k others for this multiplier sign
    # cannot improve the top-k dual sum. Keep the full set for the primal search.
    from bisect import insort
    fronts={}
    for sign in (1,-1):
        for c,ids in groups.items():
            z=[]; keep=[]
            for i in ids:
                v=sign*w[i]
                if len(z)<10 or v<z[-1]:
                    keep.append(i);insort(z,v)
                    if len(z)>10:z.pop()
            fronts[sign,c]=keep
    if recover:
        floorloss=0
    # A collection needs revaluation only when one of its own outputs changes.
    live={};low_net={};blocked=set()
    for L,H in zip(cut,cut[1:]):
        A=F(L,10*den)
        for c in sorted(changes[L]):
            live.pop(c,None);low_net.pop(c,None);blocked.discard(c)
            out=list(outputs(t,c,st,A))
            if guard and any(abs(v-b)<=F(guard,10000) for _,v in out for b in CUT):
                blocked.add(c);continue
            gaps=[n for n,_ in out if n not in q]
            if gaps: missing.update(gaps);continue
            qq=[q.quote(n,v) for n,v in out]
            if None in qq:continue
            vals=[z*(1000000-down) for z in qq]
            live[c]=sum(vals)*(180//len(vals));low_net[c]=min(vals)*1800
        guarded+=len(blocked)
        gain=dict(live);floor=dict(low_net)
        if recover:
            # If net minimum outcome is m, total cost must not exceed m / recovery.
            # For each potential minimum eliminate groups that cannot pay even
            # for their cheapest element plus the cheapest nine from >= that floor.
            for c in gain:floor[c]=floor[c]*10000//recover
            work={}
            prices10=[]
            for c in sorted(gain,key=lambda c:-floor[c]):
                for i in first.get(c,[]):
                    insort(prices10,price[i])
                    if len(prices10)>10:prices10.pop()
                work[floor[c]]=sum(prices10[:9]) if len(prices10)>=9 else None
            # An included group need not itself be the minimum. For its members
            # use the *largest* residual budget from any floor no greater than theirs.
            residual={}; room=-1
            for bound in sorted(work):
                if work[bound] is not None:room=max(room,min(bound,allowed)-const-work[bound])
                residual[bound]=room
            gain={c:v for c,v in gain.items() if c in first and price[first[c][0]]<=residual[floor[c]]}
        if not required<=gain.keys(): continue
        top=nlargest(k,(gain[c]-price[i] for c in gain for i in first.get(c,[])))
        if len(top)<k:continue
        base=sum(gain[rows[i].col] for i in fixed)-const
        cap0=min([allowed]+[floor[c]+floorloss for c in required])
        if const>cap0:continue
        regions.append((base+sum(top),L-fsum,H-1-fsum,base,cap0,gain,floor))
    best=0 if positive else None; chosen=None; used=0; pending=None; visited=0
    def submit(sel,score):
        if windows is not None:return
        nonlocal best,chosen
        if best is None or score>best:best=score;chosen=fixed+list(sel)
    def pending_bound(ub):
        nonlocal pending
        pending=ub if pending is None else max(pending,ub)
    for ub,L,H,base,cap0,gain,floor in sorted(regions,key=lambda x:-x[0]):
        if best is not None and ub<=best:break
        if not k:submit([],base);continue
        if used>=nodes:pending_bound(ub);break
        visited+=1
        end_region=min(nodes,used+regional_limit) if regional_limit else nodes
        def probe(lam,cache):
            pairs=nlargest(k,cache,key=lambda pair:pair[1]*den-lam*w[pair[0]]) if lam else nlargest(k,cache,key=lambda pair:pair[1])
            top=[p[0] for p in pairs]
            s=sum(w[i] for i in top);z=sum(p[1] for p in pairs)+base
            if L<=s<=H and const+sum(price[i] for i in top)<=min(cap0,min(floor[rows[i].col]+floorloss for i in top)):
                submit(top,z)
            return z+(lam*((H if lam>=0 else L)-s))//den,s,z,top
        tight,s,z,seed=probe(0,[(i,gain[c]-price[i]) for c in gain for i in first.get(c,[])])
        mult=0
        if best is not None and tight<=best: continue
        if s>H or s<L:
            sign,target=(1,H) if s>H else (-1,L)
            cache=[(i,gain[c]-price[i]) for c in gain for i in fronts.get((sign,c),[])]
            left,right=0,Y
            sl,zl=s,z
            for j in range(32):
                b,sr,zr,top=probe(sign*right,cache)
                if b<tight:tight,mult,seed=b,sign*right,top
                if best is not None and tight<=best:break
                if sign*(sr-target)<=0:break
                left,right,sl,zl=right,right*2,sr,zr
            # Supporting lines of the cardinality relaxation intersect close to the minimum.
            # Any sampled multiplier is valid even when iteration stops early.
            for j in range(18):
                if right-left<2 or (best is not None and tight<=best):break
                mid=sign*(zl-zr)*den//(sl-sr) if sl!=sr else left
                if not left<mid<right:mid=(left+right)//2
                b,v,z,top=probe(sign*mid,cache)
                if b<tight:tight,mult,seed=b,sign*mid,top
                if v==target or b>=tight and v in (sl,sr) and abs((zl-zr)*den-sign*mid*(sl-sr))<=abs(sl-sr):break
                if sign*(v-target)>0:left,sl,zl=mid,v,z
                else:right,sr,zr=mid,v,z
        if best is not None and tight<=best:continue
        if series_bounds is not None:
            # Tighten the price/wear dual independently for every collection budget.
            # Exact integer scores. For each lambda the best m copies from a series
            # are a prefix, so a 2-D knapsack gives a valid upper bound.
            bounds=[None]*11
            for lam in sorted({0,mult,mult//2,mult*2,mult*3//4,mult*5//4}):
                dp={(0,0):0}
                for c in gain:
                    prefix=list(accumulate(nlargest(10,((gain[c]-price[i])*den-lam*w[i] for i in fronts[1 if lam>=0 else -1,c]))))
                    if not prefix:continue
                    for (total,num),profit in list(dp.items()):
                        for m,profit0 in enumerate(prefix[:10-total],1):
                            state=(total+m,num+1)
                            if state not in dp or dp[state]<profit+profit0:dp[state]=profit+profit0
                for num in range(1,11):
                    if (10,num) not in dp:continue
                    b=(dp[10,num]+lam*(H if lam>=0 else L))//den
                    if bounds[num] is None or b<bounds[num]:bounds[num]=b
            series_bounds.append([max(0,x or 0) for x in bounds])
            continue
        if windows is not None:
            scores=sorted(((gain[r.col]-price[i])*den-mult*w[i],i) for i,r in enumerate(rows) if r.col in gain)[::-1]
            lim=scores[9][0]-tight*den
            cand=[(rows[i],(gain[rows[i].col]-price[i])/Y) for z,i in scores if z>lim]
            windows.append((F(L,den),F(H,den),tight/Y,cand))
            continue
        if recover and best is not None:
            # Simultaneously account for the worst output, wear and cost.
            # Sort possible minimum-floor groups in descending order.
            # Try valid nonnegative cost multipliers, plus both directions of wear.
            def bound_risk(lam,mu):
                byfloor=defaultdict(list)
                for c in gain:
                    for i in fronts[1 if lam>=0 else -1,c]:
                        byfloor[floor[c]].append((gain[c]-(1+mu)*price[i])*den-lam*w[i])
                top=[]; u=None
                for barrier in sorted(byfloor,reverse=True):
                    scores=byfloor[barrier]
                    top=nlargest(k,top+scores)
                    if len(top)<k:continue
                    # One member must belong to a collection attaining the barrier.
                    v=sum(top[:-1])+min(top[-1],max(scores))
                    val=base+mu*(min(allowed,barrier)-const)+(v+lam*(H if lam>=0 else L))//den
                    u=val if u is None else max(u,val)
                return u
            for mu,lam in [(0,mult),(1,0),(3,0),(8,0),(1,mult),(1,mult*2),(3,mult*4),(7,mult*8),(24,0)]:
                if tight<=best:break
                u=bound_risk(lam,mu)
                if u is not None:tight=min(tight,u)
            if tight<=best:continue
        # For each candidate, at most k-1 other unconstrained contributions can be added.
        other=sum(nlargest(k-1,(gain[c]-price[i] for c in gain for i in first.get(c,[]))))
        # Price-independent upper bound on the other k-1 adjusted contributions.
        cutoff=None
        if best is not None:
            adj9=nlargest(k-1,((gain[c]-price[i])*den-mult*w[i] for c in gain for i in fronts.get((1 if mult>=0 else -1,c),[])))
            cutoff=(best+1-base)*den-mult*(H if mult>=0 else L)-sum(adj9)
        pool=[]
        for c in gain:
            for i in groups.get(c,[]):
                if best is not None and base+other+gain[c]-price[i]<=best: break
                if cutoff is not None and (gain[c]-price[i])*den-mult*w[i]<cutoff:continue
                if const+price[i]<=min(cap0,floor[c]+floorloss):pool.append(i)
        if len(pool)<k:continue
        values={i:gain[rows[i].col]-price[i] for i in pool}
        maxcost={i:floor[rows[i].col]+floorloss for i in pool}
        if sum(nlargest(k,(w[i] for i in pool)))<L or -sum(nlargest(k,(-w[i] for i in pool)))>H:continue
        adj={i:values[i]*den-mult*w[i] for i in pool}
        if not recover and loss is None and cap is None and len(pool)>15:
            # Feasible single swaps provide an incumbent. Never used as an upper bound.
            sw0=sum(w[i] for i in seed);z0=base+sum(gain[rows[i].col]-price[i] for i in seed)
            rest=set(seed)
            for i in seed:
                z1=z0-gain[rows[i].col]+price[i]
                l,h=L-sw0+w[i],H-sw0+w[i]
                for j in pool:
                    if j not in rest and l<=w[j]<=h and (best is None or z1+values[j]>best):
                        submit([a for a in seed if a!=i]+[j],z1+values[j])
        if best is not None:
            other_adj=sum(nlargest(k-1,adj.values()))
            threshold=(best+1-base)*den-mult*(H if mult>=0 else L)-other_adj
            pool=[i for i in pool if adj[i]>=threshold]
            if len(pool)<k:continue
        if len(pool)>branch_at and not recover and loss is None and cap is None:
            # Reoptimize the cardinality dual after branching on an asset that differs
            # between two supporting solutions. Each stack entry covers disjoint subsets.
            # A stale bound is conservative. All rounding is downward on upper bounds.
            stack=[(pool,(),base,0,tight)]
            while stack:
                cand,selected,z0,s0,parent=stack.pop()
                if best is not None and parent<=best:continue
                if used>=end_region:
                    pending_bound(max([parent]+[node[-1] for node in stack]));break
                used+=1
                r=k-len(selected)
                if len(cand)<r or s0>H:continue
                if r==0:
                    if L<=s0<=H:submit(selected,z0)
                    continue
                if r==1:
                    a=max((i for i in cand if L<=s0+w[i]<=H),key=values.get,default=None)
                    if a is not None:submit(selected+(a,),z0+values[a])
                    continue
                def dual(p,d):
                    # lambda = p/d. w is integer, in units of 1/den.
                    sc={i:values[i]*d-p*w[i] for i in cand}
                    top=nlargest(r,cand,key=sc.get)
                    u=z0+sum(values[i] for i in top);s=s0+sum(w[i] for i in top)
                    if L<=s<=H:submit(selected+tuple(top),u)
                    b=u+p*((H if p>=0 else L)-s)//d
                    return b,s,u,top,sc,p,d
                a=dual(0,1)
                if (best is not None and a[0]<=best) or L<=a[1]<=H:continue
                positive_dir=a[1]>H
                target=H if positive_dir else L
                extreme=(nlargest if not positive_dir else nsmallest)(r,cand,key=w.__getitem__)
                e=s0+sum(w[i] for i in extreme)
                if (e>H if positive_dir else e<L):continue
                b=(None,e,z0+sum(values[i] for i in extreme),extreme)
                capdual=a
                for iteration in range(30):
                    if a[1]==b[1]:break
                    p,d=a[2]-b[2],a[1]-b[1]
                    if d<0:p,d=-p,-d
                    trial=dual(p,d)
                    if trial[0]<capdual[0]:capdual=trial
                    if best is not None and capdual[0]<=best:break
                    if trial[1] in (a[1],b[1]):break
                    if (trial[1]>target if positive_dir else trial[1]<target):a=trial
                    else:b=trial
                bound,_,_,top,sc,p,d=capdual
                bound=min(parent,bound)
                if best is not None and bound<=best:continue
                if best is not None:
                    threshold=(best+1-z0)*d-p*((H if p>=0 else L)-s0)-sum(sc[i] for i in top[:-1])
                    cand=[i for i in cand if sc[i]>=threshold]
                    if len(cand)<r:continue
                diff=set(a[3])^set(b[3])
                pivot=max((i for i in cand if i in diff),key=lambda i:abs(r*w[i]-(target-s0)),default=cand[0])
                rest=[i for i in cand if i!=pivot]
                stack.append((rest,selected,z0,s0,bound))
                stack.append((rest,selected+(pivot,),z0+values[pivot],s0+w[pivot],bound))
            continue
        pool.sort(key=lambda i:(-adj[i],i))
        pref=[0]+list(accumulate(adj[i] for i in pool))
        N=len(pool);minp=[0]*(N+1);minw=[0]*(N+1);maxw=[0]*(N+1)
        for j in range(N-1,-1,-1):
            i=pool[j]
            minp[j]=min(price[i],minp[j+1]) if j+1<N else price[i]
            minw[j]=min(w[i],minw[j+1]) if j+1<N else w[i]
            maxw[j]=max(w[i],maxw[j+1])
        # Minimum additional price for r distinct remaining items.
        if recover:
            cheap=[[0]*(N+1)]
            for a in range(1,k+1):
                v=[10**36]*(N+1)
                for j in range(N-a,-1,-1):v[j]=min(v[j+1],price[pool[j]]+cheap[-1][j+1])
                cheap.append(v)
        sel=[]
        def walk(j,r,total,cost,z,limit):
            nonlocal used
            while j+r<=N:
                bound=z+(pref[j+r]-pref[j]+mult*((H if mult>=0 else L)-total))//den
                if best is not None and bound<=best:return
                if used>=end_region:pending_bound(min(tight,bound));return
                if cost+(cheap[r][j] if recover else r*minp[j])>limit or total+r*minw[j]>H or total+r*maxw[j]<L:return
                i=pool[j];j+=1;used+=1
                newcap=min(limit,maxcost[i]);cc=cost+price[i];ss=total+w[i]
                if cc>newcap or ss>H:continue
                if r==1:
                    if ss>=L:submit(sel+[i],z+values[i])
                else:
                    sel.append(i);walk(j,r-1,ss,cc,z+values[i],newcap);sel.pop()
        walk(0,k,0,const,base,cap0)
    cert=pending is None or (best is not None and pending<=best)
    upper=best if cert else pending
    result=None
    if chosen:
        a=sum(rows[i].w for i in chosen)/10
        val={n:q.quote(n,v) for c in {rows[i].col for i in chosen} for n,v in outputs(t,c,st,a)}
        result=details([rows[i] for i in chosen],val,up,down,fee)
    if result:
        require(result['ev_ticks']==best,'internal score mismatch')
        require(result['worst_usd']+1e-9>=-(1-recover/10000)*result['total_cost_usd'],'loss failure')
    return dict(status=('OPTIMAL_PRICED' if result else ('NO_POSITIVE_PRICED' if positive else 'NO_FEASIBLE_PRICED')) if cert else 'NODE_LIMIT',
                recover_bps=recover,positive_only=positive,total_unique=len(rows),tier=t,st=st,wear_regions=len(cut)-1,searched_regions=visited,
                missing_quotes=sorted(missing),guarded_collection_intervals=guarded,nodes=used,
                upper_usd=upper/Y if upper is not None else None,
                gap_usd=(upper-best)/Y if best is not None else None,best=result)
