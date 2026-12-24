"""Offline diagnostics. Keep observed orders separate from hypothetical discounts."""
from collections import Counter, defaultdict
from itertools import combinations
from math import inf
from time import monotonic
import flex314 as flex
import core314 as c
import target314 as m

SLOPES=(-200.,-80.,-32.,-12.,-5.,-2.,-1.,-.25,0.,.25,1.,2.,5.,12.,32.,80.,200.)


def fixed(gate, extra, count):
    """Minimum common discount for one fixed basket, sites and wear unchanged.
    The equality point can still fail a strict third-order test.
    """
    net=gate['net']
    need=max(0.,1.-net[1],-net[2])
    picks=gate['picks']
    def spend(slots,discount):
        rows=[(None,None,site,price*(1-discount if i in slots else 1))
              for i,(_,site,price,_) in enumerate(picks)]
        return m.cost(rows,extra)
    cost=spend((),0.)
    c.check(len(picks)==10 and abs(cost-gate['cost'])<1.e-6)
    limit=cost-need
    def best(d):
        return min((spend(slots,d),slots) for slots in combinations(range(10),count))
    low,high=0.,1.
    if best(1.)[0]>limit+1.e-9:
        return None
    if need>0:
        for _ in range(40):
            mid=(low+high)/2
            if best(mid)[0]>limit:
                low=mid
            else:
                high=mid
    else:
        high=0.
    paid,slots=best(high)
    nominal=sum(picks[i][2] for i in slots)
    return dict(slots=list(slots),discount=high,original=nominal,combined_at_boundary=nominal*(1.-high),
                cost_at_boundary=paid,strict_third_binds=net[2]<=net[1]-1.)


def line_cost(values,slope,frac):
    """Distinct items, up to six slots and two discounts in one collection.
    The top six of each price class suffice since at most five others are taken.
    """
    costs=[(c.BUY*p+slope*w,c.BUY*p*(1.-frac)+slope*w) for p,w in values]
    ids=set()
    for j in range(2):
        ids.update(sorted(range(len(costs)),key=lambda i:costs[i][j])[:6])
    dp=[[inf]*3 for _ in range(7)]
    dp[0][0]=0.
    for i in ids:
        a,b=costs[i]
        for k in range(6,0,-1):
            for j in range(3):
                dp[k][j]=min(dp[k][j],dp[k-1][j]+a,dp[k-1][j-1]+b if j else inf)
    return dp


def ceilings(profile,rows,book,extra,frac,stop=None,targets=None):
    """Upper bounds on min(net3, net2 - 1) over ALL observed mixes.
    Ignore the second site charge and residual. At each slope relax the wear
    interval, but count a float only once and distribute discounts across groups.
    """
    groups=defaultdict(dict)
    for g,key,site,price,w,name in rows:
        if key in groups[g]:
            c.check(w==groups[g][key][1])
        groups[g][key]=min(groups[g].get(key,(price,w)),(price,w))
    counts=Counter({g:len(a) for g,a in groups.items()})
    curves={(g,t):line_cost(data.values(),t,frac) for g,data in groups.items() for t in SLOPES}
    masks={}
    caps=[None]*3
    for mix,prob,lo,hi in flex.allocations(profile,book,counts):
        if stop and stop.is_set():
            from collector import Problem
            raise Problem('STOPPED')
        receipts=[sum(q*book[n][i]*c.SELL for n,q in prob.items()) for i in (1,2)]
        if (min(book[n][2]*.9506*.98 for n in prob)<12. or
                max(book[n][2]*q*c.SELL for n,q in prob.items())>.45*receipts[1]+1e-10):
            continue
        signature=tuple(mix.items())
        if signature not in masks:
            lines=[]
            for t in SLOPES:
                amounts=[0.,inf,inf]
                for g,k in signature:
                    line=curves[g,t][k]
                    amounts=[min(amounts[j-i]+line[i] for i in range(j+1)) for j in range(3)]
                lines.append((t,amounts))
            masks[signature]=lines
        for j in (0,1,2):
            lower=max(v[j]-10*t*(hi if t>0 else lo) for t,v in masks[signature])+.99+c.SITE+extra
            score=min(receipts[1],receipts[0]-1)-lower+1e-6
            if targets is not None and j and score>=0.:
                targets.append((score,j,frac,mix,prob,lo,hi))
            if caps[j] is None or score>caps[j]:
                caps[j]=score
    return caps


def diagnose(name,rows,book,result,extra,stop=None):
    p=flex.profile(name)
    targets=[]
    half=ceilings(p,rows,book,extra,.5,stop,targets)
    free=ceilings(p,rows,book,extra,1.,stop,targets)
    limits=dict(base=half[0],one_half=half[1],two_half=half[2],one_free=free[1],two_free=free[2])
    out=dict(margin_ceiling=limits,excluded=[k for k,v in limits.items() if v is not None and v<0],
             third_missing=[n for n in p['outputs'] if len(book.get(n,()))<3])
    gate=result['best_gate']
    if targets and not result['passed']:
        out['rebalanced']=witnesses(p,rows,book,extra,targets,stop)
    if not gate:
        return out
    loss={n:q*c.SELL*(book[n][0]-book[n][2]) for n,q in gate['prob'].items()}
    nets=gate['net']
    c.check(abs(sum(loss.values())-nets[0]+nets[2])<1e-6)
    c.check(limits['base'] is not None and min(nets[2],nets[1]-1)<=limits['base']+1.e-6)
    out.update(drop_by_output=dict(sorted(loss.items(),key=lambda t:-t[1])),
               fixed_shortfall=max(0.,1.-nets[1],-nets[2]),
               fixed_one=fixed(gate,extra,1),fixed_two=fixed(gate,extra,2),
               fixed_net5=(sum(q*c.SELL*book[n][4] for n,q in gate['prob'].items())-gate['cost']
                           if all(len(book[n])>=5 for n in gate['prob']) else None))
    return out


def witnesses(p,rows,book,extra,targets,stop,seconds=4.):
    """Bounded witness search. Duplicate each discount-eligible group with a
    separate quota. The shared identity key still prevents using a skin twice.
    Check any proposed witness against the original, unsplit group structure.
    """
    deadline=monotonic()+seconds
    out={}
    tests=0
    bids={k:v[:3] for k,v in book.items()}
    for cap,n,frac,mix,prob,lo,hi in sorted(targets,key=lambda x:(x[2],x[1],-x[0])):
        if str(n) in out:
            continue
        for names in sorted(set(combinations(sorted(g for g in mix for _ in range(mix[g])),n))):
            if stop and stop.is_set():
                from collector import Problem
                raise Problem('STOPPED')
            if tests>=50 or monotonic()>=deadline:
                return dict(tested=tests,stopped_early=True,examples=out)
            tests+=1
            quota=Counter(names)
            alloc={g:k-quota[g] for g,k in mix.items() if k>quota[g]}
            alloc.update({g+'*':k for g,k in quota.items()})
            # Keep originals for the final fee calculation. A tiny positive
            # price in the search breaks ties in favor of cheaper materials.
            pool=[(*r,False) for r in rows]
            for g,key,site,price,w,name in rows:
                if g in quota:
                    pool.append((g+'*',key,site,price*max(1.e-8,1.-frac),w,name,True))
            plan=m.plan(pool,alloc,lo,hi,extra,budget=12000)
            if not plan['chosen']:
                continue
            original={(r[1],r[2]):r for r in sorted(rows,key=lambda r:-r[3])}
            picked=[original[r[1],r[2]] for r in plan['chosen']]
            case={'outputs':{t:p['outputs'][t] for t in prob},'allocation':mix}
            base=m.mark(case,picked,bids,extra)
            if base['peak']>.45 or base['minimum']<12:
                continue
            base['picks']=[[r[5],r[2],r[3],r[4]] for r in picked]
            boundary=fixed(base,extra,n)
            if not boundary or boundary['discount']>frac+1.e-8:
                continue
            example=[r[:3]+(r[3]*(1-frac),)+r[4:] if i in boundary['slots'] else r
                     for i,r in enumerate(picked)]
            stressed=m.mark(case,example,bids,extra)
            if stressed['passed']:
                out[str(n)]=dict(mix=mix,baseline=base['net'],picks=base['picks'],
                                 discount_test=frac,scenario_net=stressed['net'],boundary=boundary)
                break
    return dict(tested=tests,stopped_early=False,examples=out)
