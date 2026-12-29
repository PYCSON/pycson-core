"""Reverse guarded outcomes into ten exact purchases. No depth imputation."""
from itertools import product
import json
from math import ceil
from pathlib import Path

import engine315 as e
import fit316 as old
import pulse315 as p

SCALE = 10*e.UNIT
OPTIONS = ('best', 'best3', 'g55')
LIMIT = 32_000_000


def catalog(st=True):
    scope = json.loads(Path(__file__).with_name('scope316.json').read_text(encoding='utf8'))
    profile = {'inputs': {}, 'outputs': {}}
    for g, sides in scope.items():
        for side, entries in sides.items():
            for base, a, b in entries:
                for k, grade in enumerate(e.target.GRADES):
                    l, h = e.target.EDGES[k:k+2]
                    if max(l,a/100) >= min(h,b/100):
                        continue
                    title = (e.ST if st else '')+base+' ('+grade+')'
                    profile[side][title] = (g,a/100,b/100)+((k,) if side=='outputs' else ())
    return profile


ST = catalog()
NORMAL = catalog(False)


def proceeds(profile, book):
    return {n: tuple(.99*(e.SELL*q-.99) for q in line[2:5])
            for n,line in e.ladder(profile,book).items()
            if len(line)>=5 and .99*(e.SELL*line[3]-.99)>=12}


def zones(profile, cash, groups):
    """Each intersection appears at a left edge. Rejoin complete intervals
    at a leaf so unused series never cut through a feasible region.
    """
    families = {}
    for name in cash:
        g, a, b, k = profile['outputs'][name]
        if g not in groups:
            continue
        l = max(0., (e.target.EDGES[k]+(e.target.GUARD if k else 0)-a)/(b-a))
        h = min(1., (e.target.EDGES[k+1]-(e.target.GUARD if k<4 else 0)-a)/(b-a))
        if l<h:
            families.setdefault(g,{}).setdefault(name.rsplit(' (',1)[0],[]).append(
                (ceil(l*SCALE), ceil(h*SCALE), name))
    areas = []
    for g, skins in families.items():
        if len(skins)!=2:
            continue
        for x,y in product(*skins.values()):
            lo, hi = max(x[0],y[0]), min(x[1],y[1])
            if lo<hi:
                areas.append((lo,hi,g,(x[2],y[2])))
    for t in sorted({v[0] for v in areas}):
        lines = {g:(l,h,n) for l,h,g,n in areas if l<=t<h}
        if len(lines)>=2:
            yield lines


def recompute(mix, titles, cash, cost):
    """Exact proceeds for this output assignment. Quotes already net."""
    if len(mix)<2 or sum(mix.values())!=10 or set(titles)!=set(mix):
        return None
    legs = {t:n/20 for g,n in mix.items() for t in titles[g]}
    if len(legs)!=2*len(mix) or any(t not in cash for t in legs):
        return None
    pay = [sum(w*cash[t][k] for t,w in legs.items()) for k in range(3)]
    if any(w*cash[t][0]>.45*(pay[1]+w*(cash[t][0]-cash[t][1]))+1e-10
           for t,w in legs.items()):
        return None
    net = [v-cost for v in pay]
    return dict(net=net, margin=old._margin(net),
                loss_weight4=sum(w for t,w in legs.items() if cash[t][2]<cost))


def solve(rows, book, st=True, extra=0., limit=LIMIT):
    """Prune subtrees by upper bounds. Ordinary and StatTrak runs are separate."""
    profile = ST if st else NORMAL
    if len(rows)>4000:
        raise e.Budget('rows')
    if any(row[1]!='W' for row in rows):
        raise ValueError('single venue required')
    extra = e.amount(extra)
    seq = e.merge(e.item(profile,row) for row in rows)
    return _search(profile,seq,proceeds(profile,book),extra,limit,st)


def _search(profile,seq,cash,extra,limit,st,fixed=(),minimum=None):
    """Optimistic bounds may ignore required tickets. A leaf must pay for
    every fixed ticket and fill the remaining slots from a disjoint pool.
    """
    work = e.Work(limit)
    fixed_keys = {x.key for x in fixed}
    if len(fixed_keys)!=len(fixed) or not fixed_keys.issubset({x.key for x in seq}):
        raise ValueError('fixed tickets')
    forced = {}
    for x in fixed:
        g = profile['inputs'][x.skin][0]
        forced[g] = forced.get(g,0)+1
    wear = sum(x.norm for x in fixed)
    paid = sum(x.price for x in fixed)
    decks = {}
    for x in seq:
        decks.setdefault(profile['inputs'][x.skin][0],[]).append(x)
    regions = [z for z in zones(profile,cash,decks) if forced.keys()<=z.keys()]
    valid = set().union(*regions)
    free = {g:[x for x in decks[g] if x.key not in fixed_keys] for g in valid} if fixed else decks
    freeproj = {(g,n):v for g in valid for n,v in enumerate(zip(*p.projections(free[g])))}
    proj = dict(freeproj)
    for g in forced.keys() & valid:
        # For n below the required count the suffix is relaxed. For every
        # admissible n add exactly the fixed tilted prices to free slots.
        must = [x for x in fixed if profile['inputs'][x.skin][0]==g]
        offset = tuple(sum(x.price*e.UNIT+s*x.norm for x in must) for s in p.SLOPES)
        for n in range(min(9,len(decks[g]))+1):
            take = min(n,len(must))
            add = offset if take==len(must) else (0,)*len(offset)
            proj[g,n] = tuple(x+y for x,y in zip(freeproj[g,n-take],add))
    results = dict(best=None,best3=None,g55=None,regions=len(regions),eligible=0,
                   evaluated=0,pruned=0,groups=len(valid),depth=len(cash))
    layers, seen = {}, set()
    slopes = p.SLOPES
    ratio = e.BUY/(1000*e.UNIT)

    def evaluate(jobs,lines):
        mix = dict(jobs)
        if any(mix.get(g,0)<n for g,n in forced.items()):
            return
        names = {g:lines[g][2] for g in mix}
        key = tuple(sorted((g,n,names[g]) for g,n in jobs))
        if key in seen:
            return
        seen.add(key)
        income = recompute(mix,names,cash,0.)
        if not income:
            return
        results['eligible']+=1
        lo = max(lines[g][0] for g in mix)
        hi = min(lines[g][1] for g in mix)
        floor = max(sum(v)-s*(hi if s>=0 else lo)
                    for s,v in zip(slopes,zip(*(proj[j] for j in jobs))))
        mincost = old._bill((floor+e.UNIT-1)//e.UNIT)+extra
        tags = OPTIONS if mix==old.G55 else ('best','best3')
        def value(tag,z):
            return z['net'][1] if tag=='best3' else z['margin']
        if minimum is not None and income['margin']-mincost < minimum-1e-8:
            return
        if all(results[t] and value(t,income)-mincost<value(t,results[t])-1e-7 for t in tags):
            return
        results['evaluated']+=1
        rest = tuple((g,n-forced.get(g,0)) for g,n in jobs if n>forced.get(g,0))
        if minimum is None:
            chosen = old._cheapest(rest,lo-wear,hi-wear,free,freeproj,layers,work)
        else:
            # Even if every other slot were filled at its floor, no single
            # ticket above this cap could improve on the incumbent. Omitting
            # the small top-up penalty only relaxes the cap. No layer reuse
            # across different price cuts.
            maximum = ceil((income['margin']-minimum-e.SITE-extra)*1000/e.BUY)
            slack = maximum-paid-sum(x.price for g,n in rest for x in free[g][:n])
            if slack<0:
                return
            limited = {g:[x for x in free[g] if x.price<=free[g][n-1].price+slack] for g,n in rest}
            chosen = old._cheapest(rest,lo-wear,hi-wear,limited,freeproj,{},work)
        if not chosen:
            return
        face,picks = chosen
        face += paid
        picks = tuple(picks)+fixed
        total = sum(x.norm for x in picks)
        if not lo<=total<hi or len({x.key for x in picks})!=10:
            raise ArithmeticError('basket')
        cost = old._bill(face)+extra
        detail = recompute(mix,names,cash,cost)
        plan = dict(mix=mix,outputs=names,mean=total/SCALE,items=[x.export() for x in picks],
                    cost=cost,**detail)
        for t in tags:
            if not results[t] or value(t,plan)>value(t,results[t]):
                results[t]=plan

    def add_region(lines):
        income = {g:(cash[a][1]+cash[b][1])/20 for g,(_,_,(a,b)) in lines.items()}
        order = sorted(lines,key=lambda g:income[g]-decks[g][0].price*e.BUY/1000,reverse=True)
        m = len(order)
        # Bound the second/fourth differences against the third for any completion.
        delta = {g:tuple((cash[a][j]+cash[b][j])/20-income[g] for j in (0,2))
                 for g,(_,_,(a,b)) in lines.items()}
        bestdiff = [tuple(max(delta[g][j] for g in order[i:]) for j in (0,1))
                    for i in range(m)]+[(0.,0.)]
        gains = {}
        for g in order:
            for n in range(min(9,len(decks[g]))+1):
                gains[g,n] = tuple(income[g]*n-v*ratio for v in proj[g,n])
        # For each slope separately, a suffix table keeps the best possible
        # third-rank income minus tilted prices for the remaining slots.
        # Ignoring the wear of future groups only makes this more optimistic.
        suffix = [None]*(m+1)
        suffix[m] = [(0.,)*len(slopes)]
        for i in range(m-1,-1,-1):
            g = order[i]
            later = suffix[i+1]
            nx = min(9,len(decks[g]))
            tables = []
            for n in range(min(10,nx+len(later)-1)+1):
                terms = [tuple(x+y for x,y in zip(gains[g,j],later[n-j]))
                         for j in range(max(0,n-len(later)+1), min(n,nx)+1)]
                tables.append(tuple(map(max,zip(*terms))))
            suffix[i] = tables
        if len(suffix[0])<11:
            return
        floor = min(v[0] for v in lines.values())
        roof = max(v[1] for v in lines.values())
        def bound(i,k,acc,lo,hi):
            return min(a+b+s*(hi if s>=0 else lo)*ratio
                       for a,b,s in zip(acc,suffix[i][k],slopes))-e.SITE-extra
        zero = (0.,)*len(slopes)
        def walk(i,k,jobs,acc,lo,hi,ceiling):
            work.take(50)
            d2,d4 = bestdiff[i]
            joint = ceiling+min(sum(delta[g][0]*n for g,n in jobs)+d2*k-1.,
                                sum(delta[g][1]*n for g,n in jobs)+d4*k,-2*e.EPS)
            if minimum is not None and joint < minimum-1e-8:
                results['pruned']+=1
                return
            if (results['best'] and results['best3'] and
                    joint < results['best']['margin']+1e-10 and
                    ceiling < results['best3']['net'][1]+1e-10):
                results['pruned']+=1
                return
            if not k:
                evaluate(jobs,lines)
                return
            g = order[i]
            l,h,_ = lines[g]
            branches=[]
            for n in range(max(forced.get(g,0),k-len(suffix[i+1])+1),min(9,k,len(decks[g]))+1):
                new_lo,new_hi=(max(lo,l),min(hi,h)) if n else (lo,hi)
                if new_hi<=new_lo:
                    continue
                inc = tuple(a+b for a,b in zip(acc,gains[g,n]))
                cap = bound(i+1,k-n,inc,new_lo,new_hi)
                branches.append((cap,n,inc,new_lo,new_hi))
            for cap,n,inc,l2,h2 in sorted(branches,reverse=True):
                walk(i+1,k-n,jobs+((g,n),) if n else jobs,inc,l2,h2,cap)
        cap = bound(0,10,zero,floor,roof)
        return cap,lambda:walk(0,10,(),zero,floor,roof,cap)

    pending = []
    for lines in regions:
        if all(g in lines and (g,5) in proj for g in old.G55):
            evaluate(tuple(old.G55.items()),lines)
        job = add_region(lines)
        if job:
            pending.append(job)
    for _,run in sorted(pending,key=lambda z:-z[0]):
        run()
    if st and not extra and not fixed:
        results['watch']=watch(seq,cash)
    results['work']=limit-work.left
    return results


def coverage(book,known):
    focus = ('Glock-18 | Gold Toof (Well-Worn)', 'AK-47 | Asiimov (Well-Worn)',
             'M4A1-S | Vaporwave (Minimal Wear)', 'FAMAS | Commemoration (Field-Tested)')
    return {t:[len(book.get(e.ST+t,())),len(known.get(e.ST+t,()))] for t in focus}


def fill(need, pools, lo, hi):
    """Cheapest one or two replacements. The final total must stay in [lo,hi)."""
    import heapq
    left = pools[need[0]]
    if len(need)==1:
        return next(((x,) for x in left if lo<=x.norm<hi),None)
    right = sorted(pools[need[1]],key=lambda x:x.norm)
    pos = 0
    heap, pick = [], None
    for x in sorted(left,key=lambda x:-x.norm):
        # Both endpoints for y increase as x decreases. Insert each y only once.
        while pos<len(right) and right[pos].norm<hi-x.norm:
            heapq.heappush(heap,(right[pos].price,pos,right[pos]))
            pos+=1
        temp=None
        while heap:
            y=heap[0][-1]
            if y.norm<lo-x.norm:
                heapq.heappop(heap)
            elif x.key==y.key:
                temp=heapq.heappop(heap)
            else:
                if not pick or x.price+y.price<pick[0].price+pick[1].price:
                    pick=x,y
                break
        if temp:
            heapq.heappush(heap,temp)
    return pick


def repair(prior,frame,by_id):
    """Diagnostic for a broken lock only. It can never count as same-basket evidence."""
    if (prior['sid']!=frame['sid'] or prior['seq']!=frame['prev_seq']
            or prior['gap'] or frame['gap'] or frame['end_ms']<=prior['end_ms']):
        return None
    locked = prior['locked']
    avoid = {(n,r) for _,n,r,_ in locked}
    old_ids = {k for k,*_ in locked}
    fixed, wear, need = 0, 0, []
    for key,name,raw,price in locked:
        x=by_id.get(key)
        if x and x.key==(name,raw):
            fixed+=max(price,x.price)
            wear+=x.norm
        else:
            need.append(ST['inputs'][name][0])
    if not 1<=len(need)<=2:
        return None
    titles=prior['outputs']
    mix=prior['mix']
    report=dict(replace=len(need),groups=need,remaining_cost=old._bill(fixed))
    cash=proceeds(ST,frame['book'])
    base=recompute(mix,titles,cash,0.)
    if not base:
        return dict(**report,status='depth')
    report.update(caps(fixed,base))
    out={t:ST['outputs'][t] for pair in titles.values() for t in pair}
    lo,hi=(ceil(v*SCALE)-wear for v in e.target.limits({'outputs':out}))
    pool={g:[] for g in need}
    for x in e.merge(x for k,x in by_id.items() if k not in old_ids and x.key not in avoid):
        g=ST['inputs'][x.skin][0]
        if g in pool:
            pool[g].append(x)
    add=fill(need,pool,lo,hi)
    if not add:
        return dict(**report,status='no_fit')
    face=sum(x.price for x in add)
    cost=old._bill(fixed+face)
    details=recompute(mix,titles,cash,cost)
    known=recompute(mix,titles,proceeds(ST,frame['known']),cost)
    return dict(**report,status='fit',price=face/1000,cost=cost,**details,
                distinct_pass=bool(known and known['margin']>=0))


def caps(fixed,base):
    def cap(revenue):
        # Largest total face value of replacements, in whole USD mills.
        l,r=-1,max(1,ceil(1000*revenue)+1)
        while l+1<r:
            mid=(l+r)//2
            if old._bill(fixed+mid)<=revenue:
                l=mid
            else:
                r=mid
        return l/1000 if l>=0 else None
    return dict(third_cap=cap(base['net'][1]-2*e.EPS),joint_cap=cap(base['margin']),
                stress_cap=cap(base['margin']/1.01))


BASE_UMP=e.ST+'UMP-45 | Neo-Noir (Battle-Scarred)'
BASE_AUG=e.ST+'AUG | Death by Puppy (Field-Tested)'
ONE=(e.ST+'CZ75-Auto | Xiangliu (Field-Tested)',)
TWO=tuple(e.ST+'P90 | Shallow Grave ('+g+')' for g in ('Well-Worn','Battle-Scarred'))
WATCH={'xiang':(5,4,ONE),'p90':(3,5,TWO)}


def watch(seq,cash):
    """Two preregistered routes with all six outputs Field-Tested.
    Find the least-cost compatible listed ten first, then freeze its support.
    This diagnostic does not contribute to solve or to follow-up evidence.
    """
    results={}
    for key,(nu,na,targets) in WATCH.items():
        jobs=((BASE_UMP,nu),(BASE_AUG,na))+tuple((t,1) for t in targets)
        mix={}
        for title,n in jobs:
            g=ST['inputs'][title][0]
            mix[g]=mix.get(g,0)+n
        names={g:tuple(t for t,(family,_,_,k) in ST['outputs'].items()
                       if family==g and k==2) for g in mix}
        base=recompute(mix,names,cash,0.)
        if not base:
            results[key]=dict(status='depth')
            continue
        decks={t:[x for x in seq if x.skin==t] for t,_ in jobs}
        if any(len(decks[t])<n for t,n in jobs):
            results[key]=dict(status='supply')
            continue
        outs={t:ST['outputs'][t] for ns in names.values() for t in ns}
        lo,hi=(ceil(v*SCALE) for v in e.target.limits({'outputs':outs}))
        proj={(t,n):tuple(s[n] for s in p.projections(decks[t])) for t,n in jobs}
        try:
            chosen=old._cheapest(jobs,lo,hi,decks,proj,{},e.Work(2_000_000))
        except e.Budget:
            results[key]=dict(status='limit')
            continue
        if not chosen:
            results[key]=dict(status='wear')
            continue
        face,items=chosen
        fixed=sum(x.price for x in items if x.skin not in targets)
        if (len({x.key for x in items})!=10 or not lo<=sum(x.norm for x in items)<hi
                or sum(x.price for x in items)!=face):
            raise ArithmeticError('watch')
        data=caps(fixed,base)
        results[key]=dict(status='fit',fixed=fixed/1000,price=(face-fixed)/1000,**data,
                          net=[v-old._bill(face) for v in base['net']])
    return results
