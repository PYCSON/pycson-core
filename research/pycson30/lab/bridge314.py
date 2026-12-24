"""Offline bridge between 3.12/3.13 private replays and actual 3.14 order ranks.
Never report a cross-time mark as contemporary executable inventory.
"""
from collections import Counter, defaultdict
from math import ceil, inf
from pathlib import Path
import argparse
import json
import struct

from full_depth314 import panel
from verify_depth314 import solve, prune
import core314 as c
import ceiling314 as ce
import report314 as rr

TAGS = c.CATALOG
MINIMUM = dict(F=.1505, M=.1905, Z=.1905, A=.2316, K=.1505, H=.215)


def read_round(file, index=-1):
    data = json.loads(file.read_text(encoding='utf-8-sig'))
    fx, extra = data['fx'], data['extra']
    sample = rr.replay(file, None, fx, extra)[index]
    bids = {k:[p/1000 for p in prices] for k,prices in sample['bids'].items()}
    if len(bids) != 12 or any(len(v) != 3 for v in bids.values()):
        raise ValueError('need all twelve third prices for this comparison')
    return sample, bids, fx, extra


def fingerprint(name, wear):
    return name.rsplit(' (',1)[0]+'#'+struct.pack('>f',wear).hex()


def live_row(tag, raw, site, amount, fx):
    _, site, micro, norm = c.offer(tag, raw, site, amount, fx)
    return (c.series(tag), fingerprint(TAGS[tag], raw), site, micro/1e6, norm/1e9)


def union(*batches):
    """Perfect-hindsight lower quote per platform and signature. Do not infer fills."""
    quotes = {}
    for rows in batches:
        for row in rows:
            key = row[1:3]
            if key not in quotes or row[3:5] < quotes[key][3:5]:
                quotes[key] = row
    return list(quotes.values())


def components(mix, old, new):
    return {part[0]:int(part[1:])*c.SELL/20*sum(
        new[part[0]+k][2]-old[part[0]+k][2] for k in ('0','1')) for part in mix.split()}


def reprice(rows, book, sig, bids, current, extra=0):
    output = []
    shared = []
    candidates = [r for r in ce.bounds(rows,book)['records'] if r['third_max']>=0]
    for case in candidates:
        original = solve(rows,book,case['mix'])
        if original is None:
            continue
        if not original['in_band'] or original['ev']<=0<=original['upper']:
            raise ArithmeticError('ambiguous historic mark')
        if original['ev']<=0:
            continue
        keys = {fingerprint(*sig[x[1]]) for x in original['chosen'] if x[0]=='F'}
        shared.append(keys)
        changes = components(original['mix'],book,bids)
        marked = original['ev']+sum(changes.values())-extra
        receipts = [bids[s+str(j)][2]*c.SELL/20 for s,*_ in original['chosen'] for j in (0,1)]
        if abs(marked-(sum(receipts)-original['cost']-extra))>1e-7:
            raise ArithmeticError('inconsistent fixed-basket mark')
        output.append(dict(mix=original['mix'],old=original['ev'],later=marked,
                           change=changes,matched_F=len(keys & current)))
    common = set.intersection(*shared) if shared else set()
    return dict(screened=len(candidates),positive_before=len(output),
                positive_after=sum(r['later']>0 for r in output),
                repriced=sorted(output,key=lambda r:-r['later'])), common


def venue_cost(spend):
    return c.SITE+c.BUY*spend+c.RESIDUAL*max(0.,5-1.03*spend)


def optimize(rows, bids, extra=0, objective='gate', pins=(), slots=0, discount=0.,
             flagged=frozenset(), limit=None):
    """Maximise net at one rank or min(net2-1,net3) with concentration control.

    Optional fixed domestic inputs displace copies before pruning. Optional
    markdown slots choose any k observed items across venues. The discount
    follows the slot, so a cheaper, lower-wear substitute is still cheaper.
    Relax lower wear only for the bound and insist the witness itself clears it.
    """
    import numpy as np
    from scipy.optimize import milp, LinearConstraint, Bounds
    from scipy.sparse import coo_matrix
    if objective not in ('gate',1,2,3) or not 0<=slots<=10 or not 0<=discount<=1:
        raise ValueError('invalid scenario')
    exclude = {x[1] for x in pins}
    if len(exclude)!=len(pins) or (slots and pins):
        raise ValueError('incompatible pins')
    if limit is not None and (pins or slots or not 0<=limit<=10):
        raise ValueError('bad anomaly limit')
    # Never use a limited quote to discard an ordinary substitute or vice versa.
    batches = defaultdict(list)
    for x in rows:
        if x[1] not in exclude:
            batches[limit is not None and x[1:3] in flagged].append(x)
    items = [x for batch in batches.values()
             for x in prune(batch,dict.fromkeys(ce.SERIES,6))]+list(pins)
    venues = sorted({x[2] for x in items})
    original_count = len(items)
    if slots:
        items += [(s,i,v,p*(1-discount),w) for s,i,v,p,w in items]
    n,h = len(items),len(venues)
    dim = n+2*h+1
    cost = np.zeros(dim)
    cost[:n] = [c.BUY*r[3] for r in items]
    cost[n:n+h] = c.SITE
    cost[n+h:-1] = c.RESIDUAL
    equations,lo,hi = [],[],[]

    def add(terms,a=-inf,b=inf):
        equations.extend((len(lo),j,v) for j,v in terms if v)
        lo.append(a)
        hi.append(b)

    add([(j,1) for j in range(n)],10,10)
    if limit is not None:
        add([(j,1) for j,x in enumerate(items) if x[1:3] in flagged], b=limit)
    if slots:
        add([(j,1) for j in range(original_count,n)],slots,slots)
    for j in range(n-len(pins),n):
        add([(j,1)],1,1)
    add([(j,x[4]) for j,x in enumerate(items)],b=3.795)
    groups = defaultdict(list)
    for j,x in enumerate(items):
        groups[x[1]].append((j,1))
    for js in groups.values():
        if len(js)>1:
            add(js,b=1)
    for u,v in enumerate(venues):
        js = [j for j,x in enumerate(items) if x[2]==v]
        add([(j,1) for j in js]+[(n+u,-10)],b=0)
        spend = [(j,1.03*items[j][3]) for j in js]
        add(spend+[(n+u,-5),(n+h+u,1)],a=0)
    revenue = {}
    for rank in ((2,3) if objective=='gate' else (objective,)):
        rev = np.zeros(dim)
        rev[:n] = [sum(bids[r[0]+str(i)][rank-1] for i in (0,1))*c.SELL/20 for r in items]
        revenue[rank] = rev
        z = rev-cost
        z[-1] = -1
        add(list(enumerate(z)),a=.99+extra+(objective=='gate' and rank==2))
    for s in ce.SERIES:
        ids = [j for j,x in enumerate(items) if x[0]==s]
        if not ids:
            continue
        add([(j,1) for j in ids],b=6)
        if objective=='gate':
            pair = [bids[s+str(i)][2] for i in (0,1)]
            if min(pair)*.9506*.98<12:
                add([(j,1) for j in ids],b=0)
            cap = .45*revenue[3]
            cap[ids] -= max(pair)*c.SELL/20
            add(list(enumerate(cap)),a=0)
    row,col,val = zip(*equations)
    mat = coo_matrix((val,(row,col)),shape=(len(lo),dim)).tocsc()
    goal = np.zeros(dim)
    goal[-1] = -1
    sol = milp(goal,integrality=[1]*(n+h)+[0]*(h+1),
               bounds=Bounds([0]*(dim-1)+[-np.inf],[1]*(n+h)+[5]*h+[np.inf]),
               constraints=LinearConstraint(mat,lo,hi),options={'mip_rel_gap':0.,'time_limit':75})
    if sol.status==2:
        return None
    if sol.status!=0 or sol.mip_gap>1e-6:
        raise ArithmeticError('uncertified allocation')
    chosen = [r for j,r in enumerate(items) if sol.x[j]>.5]
    marked = Counter(items[j][0] for j in range(original_count,n) if sol.x[j]>.5)
    if sum(marked.values())!=slots:
        raise ArithmeticError('markdown count mismatch')
    counts = Counter(x[0] for x in chosen)
    spend = Counter()
    for s,i,v,p,w in chosen:
        spend[v] += p
    cost_value = .99+extra+sum(venue_cost(p) for p in spend.values())
    mean = sum(x[4] for x in chosen)/10
    lower = max(MINIMUM[s] for s in counts)
    if not (len(chosen)==len({x[1] for x in chosen})==10 and max(counts.values())<=6
            and exclude<={x[1] for x in chosen} and lower<=mean<.3795):
        raise ArithmeticError('bound lacks admissible witness')
    parts = [[bids[s+str(i)][rank]*k*c.SELL/20 for s,k in counts.items()
              for i in (0,1)] for rank in range(3)]
    net = [sum(x)-cost_value for x in parts]
    peak = max(parts[-1])/sum(parts[-1])
    margin = min(net[1]-1,net[2])
    if objective=='gate' and peak>.45+1e-10:
        raise ArithmeticError('peak mismatch')
    score = margin if objective=='gate' else net[objective-1]
    if abs(score+sol.fun)>1e-5 or abs(score+sol.mip_dual_bound)>1e-5:
        raise ArithmeticError('bound mismatch')
    return dict(mix=' '.join(s+str(counts[s]) for s in ce.SERIES if counts[s]),
                cost=cost_value,net=net,margin=margin,peak=peak,mean=mean,
                upper=-sol.mip_dual_bound,venues=dict(Counter(x[2] for x in chosen)),
                marked=dict(marked),chosen=chosen)


def summary(result):
    if result is None:
        return None
    return {k:v for k,v in result.items() if k!='chosen'}


def markdown(rows, bids, extra, slots):
    """Uniform hypothetical price reduction on k chosen items, step 1 basis point."""
    def run(bp):
        return optimize(rows,bids,extra,slots=slots,discount=bp/10000)
    floor, hi = 0, 10000
    free = run(hi)
    stress = run(2000)
    out = dict(free_margin=free['margin'],margin20=stress['margin'],bp=None)
    if not qualifies(free):
        return out
    if qualifies(run(0)):
        out['bp'] = 0
        return out
    while hi-floor>1:
        mid = (hi+floor)//2
        if qualifies(run(mid)):
            hi = mid
        else:
            floor = mid
    result = run(hi)
    previous = run(floor)
    if not (result['margin']>1e-6 and previous['upper']< -1e-6):
        raise ArithmeticError('uncertain discount boundary')
    out.update(bp=hi,plan=summary(result),less_discount_upper=previous['upper'])
    return out


def qualifies(res):
    return bool(res and res['net'][1]>=1 and res['net'][2]>0 and res['peak']<=.45)


def domestic(rows,bids,extra,fx,spec):
    """New site only. Max total cents, with aggregate upward USD conversion.
    The optimum with fixed domestic offers is independent of their combined price.
    """
    if not spec or any(r[2]=='X' for r in rows):
        raise ValueError('dedicated site needed')
    locked = [live_row(s,w,'X',p,fx) for s,w,p in spec]
    res = optimize(rows,bids,extra,pins=locked)
    if res is None:
        return dict(feasible=False)
    result = dict(feasible=True,matched=sum(r[1] in {x[1] for x in rows} for r in locked),
                  ask=sum(round(p*100) for s,w,p in spec),plan=summary(res))
    baseline = venue_cost(sum(r[3] for r in locked))

    def delta(cents):
        from decimal import Decimal, ROUND_CEILING
        total = Decimal(cents)/100/Decimal(str(fx))
        rounded = total.quantize(Decimal('0.000001'),rounding=ROUND_CEILING)
        return venue_cost(float(rounded))-baseline

    def ok(cents):
        return res['net'][1]-delta(cents)>=1 and res['net'][2]-delta(cents)>0

    lo,hi = len(locked),result['ask']+1
    if not ok(lo):
        result.update(cap=None,minimum_upper=res['upper']-delta(lo))
        return result
    while ok(hi):
        hi *= 2
    while hi-lo>1:
        mid = (lo+hi)//2
        if ok(mid):
            lo = mid
        else:
            hi = mid
    # Reprice the cap conservatively allowing rounding separately per item.
    lower = res['margin']-delta(lo)-(len(locked)-1)*c.BUY*1e-6
    upper = res['upper']-delta(hi)
    if lower<=1e-6 or upper>=-1e-6:
        raise ArithmeticError('uncertain cent boundary')
    result.update(cap=lo,cap_margin_min=lower,next_cent_upper=upper)
    return result


def simultaneous(rows,bids,extra,contracts,discount):
    """Best worst margin of disjoint ten-item baskets, 3 markdowns per basket.
    One platform, no cash limits or turnover assumption. Each basket charged
    independently. Reuse of the same buyer ladder is a hypothetical stress.
    """
    from scipy.optimize import milp, LinearConstraint, Bounds
    from scipy.sparse import coo_matrix
    if (contracts<1 or len({x[1] for x in rows})!=len(rows)
            or len({x[2] for x in rows})!=1 or not 0<=discount<=1
            or 7*min(r[3] for r in rows)*1.03<5):
        raise ValueError('need distinct single-site rows and no residual penalty')
    items = prune(rows,dict.fromkeys(ce.SERIES,6*contracts))
    n = len(items)
    dim = n*2*contracts+1
    equations,lo,hi = [],[],[]

    def add(terms,a=-inf,b=inf):
        equations.extend((len(lo),j,v) for j,v in terms if v)
        lo.append(a)
        hi.append(b)

    for j in range(n):
        add([(k*n+j,1) for k in range(2*contracts)],b=1)
    third = [sum(bids[r[0]+str(i)][2] for i in (0,1))*c.SELL/20 for r in items]
    second = [sum(bids[r[0]+str(i)][1] for i in (0,1))*c.SELL/20 for r in items]
    for u in range(contracts):
        start = u*2*n
        ids = range(start,start+2*n)
        add([(j,1) for j in ids],10,10)
        add([(j,1) for j in range(start+n,start+2*n)],3,3)
        add([(j,items[j%n][4]) for j in ids],b=3.795)
        if u:
            add([(j,items[j%n][4]) for j in ids]+[(j-2*n,-items[j%n][4]) for j in ids],a=0)
        for s in {x[0] for x in items}:
            part = [j for j in ids if items[j%n][0]==s]
            q = [bids[s+str(i)][2] for i in (0,1)]
            add([(j,1) for j in part],b=6 if min(q)*.9506*.98>=12 else 0)
            add([(j,third[j%n]*.45) for j in ids]+[(j,-max(q)*c.SELL/20) for j in part],a=0)
        for rank,rev in [(2,second),(3,third)]:
            add([(j,rev[j%n]-items[j%n][3]*c.BUY*(1-discount*(j>=start+n)))
                 for j in ids]+[(dim-1,-1)],a=.99+c.SITE+extra+(rank==2))
    ii,jj,vv = zip(*equations)
    matrix = coo_matrix((vv,(ii,jj)),shape=(len(lo),dim)).tocsc()
    sol = milp([0]*(dim-1)+[-1],integrality=[1]*(dim-1)+[0],
               bounds=Bounds([0]*(dim-1)+[-inf],[1]*(dim-1)+[inf]),
               constraints=LinearConstraint(matrix,lo,hi),options={'time_limit':90,'mip_rel_gap':0.})
    if sol.status==2:
        return None
    if sol.status!=0 or abs(sol.fun-sol.mip_dual_bound)>1e-5:
        raise ArithmeticError('joint search incomplete')
    used,answers = set(),[]
    for u in range(contracts):
        start = u*2*n
        js = [j for j in range(start,start+2*n) if sol.x[j]>.5]
        chosen = [items[j%n] for j in js]
        used.update(x[1] for x in chosen)
        counts = Counter(x[0] for x in chosen)
        mean = sum(r[4] for r in chosen)/10
        if not (len(used)==10*(u+1) and max(counts.values())<=6 and
                max(MINIMUM[s] for s in counts)<=mean<.3795 and sum(j>=start+n for j in js)==3):
            raise ArithmeticError('joint witness invalid')
        spend = sum(items[j%n][3]*(1-discount*(j>=start+n)) for j in js)
        cost = .99+extra+venue_cost(spend)
        net = [sum(rev[j%n] for j in js)-cost for rev in (second,third)]
        peak = max(bids[s+str(i)][2]*k*c.SELL/20 for s,k in counts.items()
                   for i in (0,1))/(net[1]+cost)
        if peak>.45+1e-10:
            raise ArithmeticError('invalid contribution')
        answers.append(dict(mix=' '.join(s+str(counts[s]) for s in ce.SERIES if counts[s]),
                            mean=mean,cost=cost,net2=net[0],net3=net[1],peak=peak,
                            margin=min(net[0]-1,net[1]),
                            marked=dict(Counter(items[j%n][0] for j in js if j>=start+n))))
    value = min(p['margin'] for p in answers)
    if abs(value+sol.fun)>1e-5:
        raise ArithmeticError('joint objective mismatch')
    return dict(margin=value,upper=-sol.mip_dual_bound,plans=answers)


def joint_upper(rows,bids,extra,contracts,discount,t=6.08,u=.94):
    """Upper bound on SUM of third nets for any disjoint contracts with
    three marked slots each. Every chosen item contributes <= its score plus
    t*wear plus u if marked. Add back the allowed totals once. Prices in USD.
    The two nonnegative multipliers were fitted on the case study; validity
    does not depend on fit. Relax minimum wear, mix caps and peak limits.
    """
    if t<0 or u<0 or not 0<=discount<=1 or len({x[1] for x in rows})!=len(rows):
        raise ValueError('invalid upper-bound parameters')
    scores = []
    for s,i,v,p,w in rows:
        gross = sum(bids[s+j][2] for j in '01')*c.SELL/20
        scores.append(gross-c.BUY*p+max(0,c.BUY*p*discount-u)-t*w)
    return (sum(sorted(scores,reverse=True)[:10*contracts])
            +contracts*(3*u+3.795*t-.99-extra-c.SITE)+1e-7)


def portfolio(rows,bids,extra):
    """20% markdown stress only. No implied frequency or measured profits."""
    first = optimize(rows,bids,extra,slots=3,discount=.2)
    if first is None:
        return None
    used = {x[1] for x in first['chosen']}
    other = optimize([x for x in rows if x[1] not in used],bids,extra,slots=3,discount=.2)
    return dict(first=summary(first),after_greedy=summary(other),
                joint=simultaneous(rows,bids,extra,2,.2),
                triple_third_sum_upper=joint_upper(rows,bids,extra,3,.2))


def menu(rows,bids,extra,current=False):
    out = dict(signatures=len({x[1] for x in rows}))
    for mode in ('all','noF','noFalak'):
        if current and mode=='noFalak':
            continue
        pool = [r for r in rows if (mode!='noF' or r[0]!='F') and
                (mode!='noFalak' or not r[1].startswith('M4A4 | Falak#'))]
        for rank in ([1,2,3,'gate'] if current else [3,'gate']):
            out[mode+str(rank)] = summary(optimize(pool,bids,extra,rank))
    return out


def run(src, paths, targets=None, index=-1):
    sample,bids,fx,extra = read_round(src,index)
    batch = union([live_row(*v,fx) for v in sample['offers']])
    if not batch or any(x[2]!='W' for x in batch):
        raise ValueError('this stress requires a W-only source')
    current = {x[1] for x in batch}
    out = dict(fx=fx,extra=extra,rank3_available=len(bids),
               verified_three_buyers=sum(len(q)==3 for q in sample['distinct'].values()),
               anonymous=sum(q[1] for q in sample['counts'].values()),
               identified=sum(q[0] for q in sample['counts'].values()),mix_count=len(list(ce.patterns(ce.SERIES))))
    out['now'] = menu(batch,bids,extra,True)
    out['markdown'] = {}
    for mode,rows in [('all',batch),('noF',[x for x in batch if x[0]!='F'])]:
        out['markdown'][mode] = {str(k):markdown(rows,bids,extra,k) for k in (1,2,3,5,10)}
    out['portfolio'] = portfolio(batch,bids,extra)
    if targets:
        out['domestic'] = {tag+str(k):domestic(
            batch if tag=='F' else [r for r in batch if r[0]!='F'],bids,extra,fx,seq[:k])
            for tag,seq in targets.items() for k in range(1,len(seq)+1)}
    if not paths:
        return out
    previous,common,ref = {},[],{}
    for code in 'ABCD':
        v = '313' if code=='D' else '312'
        raw,book,sig = panel(paths[v],v,code)
        check,keys = reprice(raw,book,sig,bids,current,extra)
        if keys:
            common.append(keys)
        rows = union([(s,fingerprint(*sig[i]),v,p,ceil(w*1e9)/1e9) for s,i,v,p,w in raw])
        previous[code] = rows
        ref[code] = dict(replay=check,overlap=len(current & {x[1] for x in rows}),
                         reopt=menu(rows,bids,extra))
    shared = set.intersection(*common) if common else set()
    merged = union(*previous.values())
    out['earlier'] = ref
    out['common_F'] = len(shared)
    out['common_F_in_current'] = len(shared & current)
    out['matched_any'] = len(current & {x[1] for x in merged})
    out['matched_all'] = len(set.intersection(current,*[{x[1] for x in g} for g in previous.values()]))
    out['prior_union'] = menu(merged,bids,extra)
    out['hindsight'] = menu(union(merged,batch),bids,extra)
    return out


if __name__=='__main__':
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('report',type=Path)
    args.add_argument('--history',type=Path,nargs=2,metavar=('R312','R313'))
    args.add_argument('--targets',type=Path,help='private JSON mapping F and M to [tag,wear,CNY] lists')
    args.add_argument('--index',type=int,default=-1,help='round index, zero-based, last by default')
    opts = args.parse_args()
    paths = dict(zip(('312','313'),opts.history)) if opts.history else None
    targets = json.loads(opts.targets.read_text(encoding='utf-8-sig')) if opts.targets else None
    print(json.dumps(run(opts.report,paths,targets,opts.index),indent=2,allow_nan=False))
