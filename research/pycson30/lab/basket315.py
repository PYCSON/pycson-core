"""B menu in 3.15. Offline conditional budgets, one actual venue fee per
funded wallet. External all-in prices and confirmed receipts stay separate.
No API calls, transactions or fill inference.
"""
from collections import Counter
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path
import argparse
import json
import math
import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix
import reverse315 as rv
from p90_315 import B, app, C, DAY, instant, number

G = {'P':'Glove','M':'Dreams & Nightmares','F':'Breakout','X':'Snakebite'}
N = {k:next(n for n,(v,*_) in B['inputs'].items() if g==v) for k,g in G.items()}
ABBR = {n:k for k,n in N.items()}
CORE = {'P':6,'M':2}
WALLETS = ('W','Market')
CARRY = 1+.05*14/365
# Seven decimal displays might be rounded or truncated. Collapse near
# matches pessimistically. Preserve exact binary32 for the original rows.
TOL = .00000012
BANDS = {k:app.target.limits({'outputs':{n:v for n,v in B['outputs'].items() if v[0]==g}})
         for k,g in G.items()}


@dataclass(frozen=True)
class Offer:
    k: str
    raw: float
    price: float
    site: str
    days: float = 0.
    err: float = 0.

    def __post_init__(self):
        if self.k not in N or self.site not in (*WALLETS,'outside','core'):
            raise ValueError('unknown input')
        number(self.price)
        app.amount(self.days)
        if self.site in WALLETS and self.days:
            raise ValueError('wallet rows must be fresh')
        if not (0<=self.err<=TOL and .15<=self.raw-self.err<=self.raw+self.err<.38):
            raise ValueError('invalid FT interval')

    def w(self, sign=0):
        return (self.raw+sign*self.err)/B['inputs'][N[self.k]][2]

    @property
    def variable(self):
        return self.price*(C.buy if self.site in WALLETS else CARRY+.05*self.days/365)

    def overlaps(self, other):
        return self.k==other.k and abs(self.raw-other.raw)<=self.err+other.err


def read_rows(rows):
    parsed = [app.item(B,row) for row in rows]
    return [Offer(ABBR[x.skin],x.raw,x.price/1000,x.site) for site in WALLETS
            for x in app.merge(o for o in parsed if o.site==site)]


def payout(counts,book):
    mix = Counter({G[k]:i for k,i in counts.items() if i})
    if sum(mix.values())!=10:
        raise ValueError('bad count')
    legs = app.weight(B,mix)
    if any(len(book[n])<3 or book[n][2]*.9506*.98<12 for n in legs):
        return None
    credit = [x*C.sell if x is not None else None for x in app.gross(B,mix,book)]
    peak = max(w*book[n][2]*C.sell for n,w in legs.items())/credit[2]
    if peak>.45+1e-10:
        return None
    return credit, peak, legs


def ledger(picks,book,extra=0.):
    if len(picks)!=10 or any(x.overlaps(y) for x,y in combinations(picks,2)):
        raise ValueError('missing or duplicate slot')
    cnt = Counter(o.k for o in picks)
    lo,hi=max(BANDS[k][0] for k in cnt),min(BANDS[k][1] for k in cnt)
    if sum(x.w(-1) for x in picks)<10*lo-1.e-10 or sum(x.w(1) for x in picks)>=10*hi:
        raise ValueError('wear infeasible')
    ret,peak,legs=payout(cnt,book)
    wallets=Counter()
    paid=0.
    for o in picks:
        if o.site in WALLETS:
            wallets[o.site]+=o.price
        else:
            paid+=o.variable
    cost=C.cost(wallets.values())+paid+app.amount(extra)
    net=[q-cost if q is not None else None for q in ret]
    return dict(counts=dict(cnt),venues=dict(Counter(x.site for x in picks)),cost=cost,
                mean=sum(x.w() for x in picks)/10,upper_room=hi-sum(x.w(1) for x in picks)/10,
                net=net,peak=peak,loss_probability=sum(w for n,w in legs.items() if book[n][2]*C.sell<cost),
                down_one=net[2]-ret[2]*.01,core_bill=sum(x.price for x in picks if x.site=='core'),
                core_carried=sum(x.variable for x in picks if x.site=='core'))


def solve(offers, book, extra=0., *, core=None, require=None, rank=3, haircut=0.):
    """Exact integer choice of 10 slots, maximizing the indicated exit rank.
    Activating a group imposes its full wear interval and peak guard.
    'core' prices are fully funded and cannot appear in the wallet twice.
    """
    if rank not in (3,4) or not 0<=haircut<1:
        raise ValueError('scenario')
    extra=app.amount(extra)
    book=app.ladder(B,book)
    core,require=core or {},require or {}
    for row in (core,require):
        if set(row)-G.keys() or any(type(v)!=int or v<0 or v>10 for v in row.values()):
            raise ValueError('quota')
    title={k:[n for n,(g,*_) in B['outputs'].items() if g==group] for k,group in G.items()}
    active={k for k,v in title.items() if all(len(book[t])>=rank and book[t][2]*.9506*.98>=12 for t in v)}
    data=[o for o in offers if o.k in active and (o.site!='core' or core.get(o.k))]
    if len(data)<10:
        return None
    m=len(data)
    flags={k:m+i for i,k in enumerate(G)}
    wallets={s:m+4+j for j,s in enumerate(WALLETS)}
    dim=m+8
    rows,low,high=[],[],[]
    def add(items,lb=-math.inf,ub=math.inf):
        rows.extend((len(low),i,x) for i,x in items if x)
        low.append(lb)
        high.append(ub)
    add([(i,1) for i in range(m)],10,10)
    def credit(k,r):
        return C.sell*sum(book[n][r-1] for n in title[k])/(10*len(title[k]))
    q3=[(i,credit(o.k,3)) for i,o in enumerate(data)]
    for k,idx in flags.items():
        a=[(i,1) for i,x in enumerate(data) if x.k==k]
        q=core.get(k,0)
        add([(i,1) for i,_ in a if data[i].site=='core'],q,q)
        add(a+[(idx,-10)],ub=0.)
        add(a+[(idx,-1)],lb=0.)
        if k in require:
            add(a,require[k],require[k])
        if not a:
            continue
        wlo,whi=BANDS[k]
        add([(i,10000*x.w(-1)) for i,x in enumerate(data)]+[(idx,-100000*wlo)],lb=0.)
        add([(i,10000*x.w(1)) for i,x in enumerate(data)]+[(idx,100000*(1-whi))],ub=99999.99999)
        cap=max(book[n][2] for n in title[k])*C.sell/(10*len(title[k]))
        add([(i,.45*x) for i,x in q3]+[(i,-cap) for i,_ in a],lb=0.)
    # All overlapping intervals at each left endpoint form a clique.
    for k in G:
        pending=[]
        for start,end,i in sorted((o.raw-o.err,o.raw+o.err,i) for i,o in enumerate(data) if o.k==k):
            pending=[(a,j) for a,j in pending if a>=start]
            if pending:
                add([(j,1) for a,j in pending]+[(i,1)],ub=1)
            pending.append((end,i))
    objective=[o.variable-credit(o.k,rank)*(1-haircut) for o in data]+[0.]*4+[C.site]*2+[C.residual]*2
    for s,j in wallets.items():
        ids=[i for i,x in enumerate(data) if x.site==s]
        add([(i,1) for i in ids]+[(j,-10)],ub=0.)
        add([(i,1) for i in ids]+[(j,-1)],lb=0.)
        add([(i,data[i].price) for i in ids]+[(j+2,1),(j,-C.min_in)],lb=0.)
    r,c,v=zip(*rows)
    mat=coo_matrix((v,(r,c)),shape=(len(low),dim)).tocsc()
    res=milp(objective,integrality=[1]*(m+6)+[0,0],
             bounds=Bounds(0,[1.]*(m+6)+[C.min_in,C.min_in]),
             constraints=LinearConstraint(mat,low,high),
             options={'mip_rel_gap':0.,'time_limit':20.})
    if res.status==2:
        return None
    if res.status or abs(res.fun-res.mip_dual_bound)>1e-5:
        raise ArithmeticError('unresolved integer search')
    selected=[o for i,o in enumerate(data) if res.x[i]>.5]
    check=ledger(selected,book,extra)
    if (any(check['counts'].get(k,0)!=q for k,q in require.items()) or
        Counter(o.k for o in selected if o.site=='core')!=Counter(core)):
        raise ArithmeticError('quota')
    score=(check['net'][rank-1]+check['cost'])*(1-haircut)-check['cost']
    if abs(score+res.fun+C.fixed+extra)>1.e-5:
        raise ArithmeticError('cost mismatch')
    return check,selected


def proxy(rows,book,discount,core=CORE,days=7,rank=3,extra=0.,haircut=0.,vary=('P','M')):
    """Counterfactual only. Copy listed W wear and reprice some funded
    quotes as all-in. One physical slot per title/float across all sources."""
    if not 0<=discount<1:
        raise ValueError('invalid discount')
    options=rows+[Offer(x.k,x.raw,x.price*1.039*(1-discount if x.k in vary else 1.),
                        'core',days) for x in rows if x.site=='W' and x.k in core]
    return solve(options,book,extra,core=core,rank=rank,haircut=haircut)


def required(rows,book,goal,core=CORE,days=7,rank=3,extra=0.,haircut=0.,vary=('P','M')):
    """Smallest common reduction on a subset of the pre-funded slots.
    At each rate take its best basket, then solve that basket's exact
    affine break-even point. Re-optimize there until the gap closes."""
    frac=0.
    for _ in range(24):
        r=proxy(rows,book,frac,core,days,rank,extra,haircut,vary)
        if not r:
            return None
        plan,parts=r
        score=(plan['net'][rank-1]+plan['cost'])*(1-haircut)-plan['cost']
        if score>=goal-1.e-6 and (frac==0 or score<=goal+1.e-6):
            return dict(fraction=frac,score=score,counts=plan['counts'],cost=plan['cost'])
        slope=sum(o.variable for o in parts if o.site=='core' and o.k in vary)/(1-frac)
        if slope<=0:
            raise ValueError('empty discount scope')
        nxt=frac+(goal-score)/slope
        if nxt>=1:
            raise ArithmeticError('first candidate needs total rebate')
        frac=max(0.,nxt)
    raise ArithmeticError('fraction not resolved')


def as_core(receipts,when):
    """External paid_usd is fully funded. Unlock after both declared
    availability and 7 days. No listing can be used as a receipt."""
    now=instant(when)
    held=[]
    for r in receipts:
        k=ABBR[r['name']]
        start,end=instant(r['acquired']),instant(r['usable'])
        if end<start or now<max(start+7*DAY,end):
            raise ValueError('invalid or unavailable inventory')
        w=app.item(B,[r['name'],'W',r['wear'],1.]).raw
        held.append(Offer(k,w,number(r['paid_usd']),'core',(now-start)/DAY))
    if Counter(x.k for x in held)!=Counter(CORE) or len({(o.k,o.raw) for o in held})!=8:
        raise ValueError('need six distinct P90 and two distinct MP7')
    return held


def refill(rows,book,held,extra=0.):
    """Conditional two-slot completion and worst loss of one available
    physical item affecting the optimum. Other removals leave it feasible."""
    if Counter(x.k for x in held)!=Counter(CORE) or not all(o.site=='core' for o in held):
        raise ValueError('invalid core')
    available=[x for x in rows if x.site in WALLETS and not any(x.overlaps(h) for h in held)]
    def pick(a):
        return solve(a+held,book,extra,core=CORE)
    r=pick(available)
    if not r:
        return None
    plan,parts=r
    support=[o for o in parts if o.site in WALLETS]
    alternatives=[]
    for o in support:
        other=pick([x for x in available if not x.overlaps(o)])
        alternatives.append(other[0]['net'][2] if other else None)
    return dict(best=plan, support=[o.k for o in support], replacement=alternatives,
                worst_single_loss=min(alternatives) if None not in alternatives else None)


def check(sample,receipts=None):
    book=rv.validate(sample)
    if sample['code']!='fowl':
        raise ValueError('only B full observations')
    rows=read_rows(sample['rows'])
    extra=sample['extra']
    ref=solve(rows,book,extra)
    out=dict(evidence='unfilled_estimate',eligible_for_review=False,
             base=ref[0] if ref else None,
             known_thirds=sum(len(x)>=3 for x in sample['known'].values()))
    if receipts is not None:
        out['conditional']=refill(rows,book,as_core(receipts,sample['started']),extra)
    elif ref:
        out['scenario_only']={f'q{rank}_{goal}':required(rows,book,goal,rank=rank,extra=extra)
                              for rank,goal in [(3,-1),(3,0),(4,-1)]}
    return out


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sample',type=Path)
    parser.add_argument('--receipts',type=Path)
    a=parser.parse_args()
    def read(p):
        return json.loads(p.read_text(encoding='utf-8-sig'))
    print(json.dumps(check(read(a.sample),read(a.receipts) if a.receipts else None),
                     ensure_ascii=False,allow_nan=False,indent=2))
