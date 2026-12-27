"""Local 3.15.2 pulse audit. No API, item identifiers, saved inventory or trades.
Amounts in USD per contract. In the returned summaries cost includes fixed exit
expense once. The other three exit charges reduce the proceeds proportionally.
"""
from collections import Counter
from dataclasses import dataclass, replace
from datetime import datetime
from itertools import combinations
import json
import math
from pathlib import Path
import sys

import independent73 as f
s,c,t=f.s,f.c,f.t
p=c.v.f.pulse


def prepare(d):
    if d.get('kind')!='double' or d.get('code')!='pulse' or d.get('market_calls')!=0:
        raise ValueError('two-pass Waxpeer pulse required')
    check=p.verify(d)
    first=p.prices(d['first'])
    now=p.prices(d['rows'])
    ref=p.references(first)
    hits=p.flags(now,ref)
    rows=c.measured(d['rows'],datetime.fromisoformat(d['started']).date())
    if not rows or any(x.venue!='W' for x in rows) or list(s.conflicts(rows)):
        raise ValueError('need distinct single-wallet identities')
    book,known=p.book_state(d['book'],d['known'])
    if any(len(seq)<4 or seq[2]*s.C.sell-s.C.fixed<12 for seq in book.values()):
        raise ValueError('require four orders and eligible third exits for every outcome')
    low={}
    for x in first:
        low[x.key]=min(x.price,low.get(x.key,x.price))
    flagged={r for r,u in zip(rows,now) if u.key in hits}
    stats=dict(initial=check['first'],grades=check['covered'],retained=len(rows),
               raised_ceiling=sum(x.price>low[x.key] for x in now),flags=len(flagged),
               priced_reference=sum(x.key in ref for x in now),outputs=len(book),
               min_orders=min(map(len,book.values())),
               titles_with_three_distinct_known=sum(len(v)>=3 for v in known.values()),
               extra=check['extra'])
    return rows,flagged,book,stats


def wallet(rows,book,extra,force=None,base=0.,pair=0.,guard=False,rank=3):
    if not 0<=base<1 or not (pair==base==0 or base<pair<1):
        raise ValueError('one non-overlapping price assumption per row')
    pool=[replace(x,face=x.face*(1-base)) for x in rows]
    offer=(2,1-(1-pair)/(1-base)) if pair else (0,0.)
    r=s.solve(pool,f.cash_book(book),guard=guard,rank=rank,forced=force,discount=offer)
    if not r:
        return None
    z,chosen=r
    terms=f.economics(z['mix'],book)
    face=sum(x.face_usd*(1-(pair if x.marked else base)) for x in chosen)
    cost=p.e.expense({'W':face},extra)
    net=[v+s.C.fixed-cost for v in terms['income']]
    if (not terms['eligible'] or abs(cost-z['cost']-extra)>1e-6 or
            any(abs(v-u-s.C.fixed+extra)>1e-6 for v,u in zip(net,z['net']))):
        raise ArithmeticError('unexpected bill or concentration')
    return dict(mix=z['mix'],cost=cost,net=net,guard3=min(net[1]-1,net[2]),
                guard4=min(net[1]-1,net[3]))


@dataclass(frozen=True)
class Point:
    wear:float
    pair:float
    eight:float
    flagged:int
    dearer:float


def envelope(rows,flagged,book,prune=True):
    """For every pair of Fowl Play quotes, minimize the other eight.

    At pair wear sum u, temporarily relax the LOWER bound. A base row with k
    cheaper, lower-wear alternatives in its group of quota k cannot improve
    this relaxation. At most k-1 such alternatives can already be selected.
    Only use the result if the eight chosen rows also meet the lower bound.
    If not, fall back to the full original problem for this u.

    As u increases the upper bound only tightens. A relaxed minimizer remains
    optimal for all larger u on which it still fits. Two zero-cost placeholders
    impose the combined wear only, never enter the bill or count as evidence.
    """
    if (not rows or len({x.day for x in rows})!=1 or list(s.conflicts(rows))
            or any(x.venue!='W' or x.uncertainty or x.marked for x in rows)):
        raise ValueError('distinct single-wallet exact observations only')
    lo,hi,_=c.terms(book)
    a=[x for x in rows if x.group!=t.B]
    b=[x for x in rows if x.group==t.B]
    if len(b)>500:
        raise ValueError('pair panel too large')
    quotes=sorted((x.wear+y.wear,x.face+y.face,int(x in flagged)+int(y in flagged),max(x.face,y.face))
                  for x,y in combinations(b,2))
    def dominated(i,x):
        return sum(y.group==x.group and y.wear<=x.wear and
                   (y.face,y.wear,j)<(x.face,x.wear,i) for j,y in enumerate(a))>=c.MIX[x.group]
    small=[x for i,x in enumerate(a) if not prune or not dominated(i,x)]
    def basis(pool,u,relax):
        slots=c.Floor(t.B,'wear only','placeholder',0.,2,u/2,1. if relax else u/2)
        return c.price(pool,[slots],book,per_quote=2,observation_day=rows[0].day)
    cost=wear=None
    used=full=0
    points=[]
    # Same open-boundary safety guard as cross3322.price.
    def fits(u,w):
        return u+w>=10*lo-1e-9 and u+w<=10*hi-1e-6+1e-10
    for u,face,n,dearer in quotes:
        if wear is None or not fits(u,wear):
            used+=1
            r=basis(small,u,True)
            if not r:
                break
            wear=sum(x.wear for x in r[1])
            cost=sum(x.face for x in r[1])
            if not fits(u,wear):
                full+=1
                wear=None
                r=basis(a,u,False)
                if not r:
                    continue
                if not fits(u,sum(x.wear for x in r[1])):
                    raise ArithmeticError('wear boundary')
                cost=sum(x.face for x in r[1])
        points.append(Point(u,face,cost,n,dearer))
    return points,dict(fowl=len(b),pairs=len(quotes),feasible=len(points),base_rows=len(a),
                       relaxed_rows=len(small),relaxed_solves=used,full_fallbacks=full)


def budgets(points,book,extra):
    if not points:
        return None
    _,_,income=c.terms(book)
    # income already deducts the fixed exit charge. The joint ceiling is
    # constrained by both the second-order buffer and the requested depth.
    cap=[(min(income[0]-1,q)-s.C.site-extra)/s.C.buy for q in income[1:]]
    if min(cap)<s.C.min_in:
        raise ValueError('outside linear wallet range')
    def one(x,base=0.,pair=0.):
        b=x.eight*(1-base)
        cost=p.e.expense({'W':b+x.pair*(1-pair)},extra)
        return dict(pair_face=x.pair,eight_face=x.eight,wear_sum=x.wear,flags_in_pair=x.flagged,
                    pair_face_limit=[v-b for v in cap],cost=cost,
                    net=[v+s.C.fixed-cost for v in income])
    out={'lowest_pair':one(min(points,key=lambda x:(x.pair,x.eight))),
         'lowest_bill':one(min(points,key=lambda x:x.pair+x.eight))}
    both=[x for x in points if x.flagged==2]
    if both:
        out['two_signals']=one(min(both,key=lambda x:x.pair+x.eight))
    # For a common percentage applied to just ONE Fowl Play, the larger
    # face is always the better target at the same pair identity and wear.
    out['minimum_single_fowl_cut']=[
        min((x.eight+x.pair-v)/x.dearer for x in points) for v in cap]
    for name,b in [('base0',0.),('base6',.06)]:
        out[name]=dict(pair20=one(min(points,key=lambda x:.8*x.pair+(1-b)*x.eight),b,.20),
                       minimum_pair_cut=[min(1-(v-x.eight*(1-b))/x.pair for x in points) for v in cap])
    out['minimum_eight_cut_at_pair20']=[min(1-(v-.8*x.pair)/x.eight for x in points) for v in cap]
    return out


def adverse(current,old):
    """Separate stress book, never presented as a simultaneous quote."""
    if not set(current)<=set(old):
        raise ValueError('incomplete comparison')
    stress={n:[min(x,y) for x,y in zip(current[n],old[n])] for n in current}
    if any(len(a)<4 or a[2]*s.C.sell-s.C.fixed<12 for a in stress.values()):
        raise ValueError('not comparable')
    return stress


def transfer(cash,stress,extra):
    """Historical cash asks only. Prices cannot be mixed with pulse rows."""
    if not cash or any(x.group not in c.MIX for x in cash):
        raise ValueError('different panel')
    out={}
    for label,fixed,cut,b in [('actual3322',c.MIX,0.,0.),('sim3322',c.MIX,.20,.06),
                              ('raw',None,0.,0.),('sim',None,.20,.06)]:
        r=f.find(cash,stress,slots=2 if cut else 0,cut=cut,base=b,force=fixed)
        if not r:
            out[label]=None
            continue
        z,w=r
        out[label]=dict(mix=z['mix'],sources=dict(Counter(x.source for x in w)),
                        ordinary_face=z['ordinary_face'],special_face=z['special_face'],
                        cost=z['bill']+s.C.fixed+extra,net=[v-extra for v in z['net']])
    if not extra:
        out['pair_only_boundaries']={str(j):f.cuts_only(cash,stress,2,j) for j in (3,4)}
    return out


def audit(d,prior=None,cash=None):
    rows,hits,book,stats=prepare(d)
    extra=stats['extra']
    regular=[x for x in rows if x not in hits]
    out=dict(observed=stats,results={},units='USD per contract incl fixed fee once')
    for code,forced in [('free_mix',None),*t.MIXES.items()]:
        out['results'][code]=dict(observed=wallet(rows,book,extra,forced),
            no_signals=wallet(regular,book,extra,forced),
            simulated20_6=wallet(rows,book,extra,forced,.06,.20))
    out['simulated20_6_joint3']=wallet(rows,book,extra,base=.06,pair=.20,guard=True)
    points,info=envelope(rows,hits,book)
    out['paired']=dict(search=info,budgets=budgets(points,book,extra))
    proof=out['paired']['budgets']
    if proof:
        for a,b in [('lowest_bill','observed'),('base6','simulated20_6')]:
            bill=(proof[a] if a=='lowest_bill' else proof[a]['pair20'])['cost']
            if abs(bill-out['results']['3322'][b]['cost'])>1e-6:
                raise ArithmeticError('independent optimization disagrees')
    if prior is not None:
        old=s.rv.validate(prior,True)
        stress=adverse(book,old)
        out['independent_exit_scenarios']={tag:c.terms(x)[2] for tag,x in
            [('prior',old),('pulse',book),('adverse_by_title',stress)]}
        if cash is not None:
            out['historical_USD_stress_only']=transfer(cash,stress,extra)
    elif cash is not None:
        raise ValueError('comparison requires earlier depth too')
    return out


def rounded(d):
    if isinstance(d,dict):
        return {k:rounded(v) for k,v in d.items()}
    if isinstance(d,(tuple,list)):
        return [rounded(v) for v in d]
    if isinstance(d,float):
        if not math.isfinite(d):
            raise ValueError('nonfinite')
        return round(d,7)
    return d


if __name__=='__main__':
    def read(path):
        return json.loads(Path(path).read_text(encoding='utf-8-sig'))
    if len(sys.argv) in (2,3):
        data=audit(*(read(a) for a in sys.argv[1:]))
    elif len(sys.argv)==10:
        pulse=read(sys.argv.pop())
        found=read(sys.argv.pop())
        previous=read(sys.argv.pop())
        prior=read(sys.argv[2])
        _,schema,_,baseline,added,_,_,_=c.i.inputs()
        cash=t.load_panels(schema,baseline,added,previous)[3]
        extra,_=c.parse_new(found,{x.name:x.group for x in baseline},schema)
        cash.extend(x for x in extra if x.venue=='proxy' and not x.source.endswith('-BR'))
        data=audit(pulse,prior,cash)
    else:
        raise SystemExit('pulse_audit315.py PULSE [DEPTH] or ARCHIVE DEPTH LIS LAND ASKS SALES PREVIOUS FOUND PULSE')
    print(json.dumps(rounded(data),indent=2,ensure_ascii=False,allow_nan=False))
