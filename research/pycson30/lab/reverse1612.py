"""1612 offline procurement. Keep public observations, historical bids and
optimistic price floors separate. No network, private identifiers or execution.
"""
from bisect import bisect_right
from collections import Counter
from dataclasses import replace
from itertools import combinations, product
from pathlib import Path
import json
import math
import sys

import numpy as np
from scipy.optimize import milp, LinearConstraint, Bounds
import pulse_audit315 as audit

t,c,s=audit.t,audit.c,audit.s
MIX={t.D:1,t.G:6,t.S:1,t.B:2}
RATE=c.PRICE
# EUR cross rates from 24 Dec 2026. Sensitivity only, not settlement FX.
FX={'USD':1.,'A$':1.0695/1.6412,'Rp':1.0695/19709.66}
SITES={'LIS','Land','CSMoney','SkinLab'}
EPS=1e-9


def read_panel(records,groups,schema):
    """Exact displayed float strings for matching across page observations.
    An explicit lock is excluded. Never infer availability from a missing lock.
    """
    index={}
    excluded=0
    for name,wear,price,src,ccy,locked in records:
        if (src not in SITES or ccy not in FX or type(locked)!=bool or
                type(price) not in (float,int) or not 0<price<1e7 or
                (ccy!='USD' and src!='CSMoney')):
            raise ValueError('unpriced source, currency or lock')
        x=c.v.intake([[name,wear,price*FX[ccy],src]],groups,schema,SITES)[0]
        if x.group not in MIX:
            raise ValueError('collection')
        if locked:
            excluded+=1
            continue
        k=(name,src,wear)
        if k not in index or index[k].face_usd<x.face_usd:
            index[k]=x
    return index,excluded


def intersection(first,second):
    rows=[max(first[k],second[k],key=lambda x:x.face_usd)
          for k in sorted(first.keys() & second.keys())]
    # One representative per connected component of overlapping wear ranges.
    # This can undercount inventory. It does not certify asset or seller identity.
    panel,counts=c.i.unique_to(rows,[])
    return rows,panel,counts


def scenario(rows,book,*,pair=0.,base=0.,extra=0.,forced=()):
    """All-in purchase below. The exit charge is already in the receipts."""
    if (not 0<=extra<1e5 or not 0<=pair<1 or not 0<=base<1 or
            any(x.marked or x.venue!='proxy' or x.day!=t.LATE for x in [*rows,*forced])):
        raise ValueError('cash asks only')
    result=t.solve(rows,MIX,book,held=forced,discount_groups={
        g:pair if g==t.B else base for g in MIX})
    if not result:
        return None,[]
    z,w=result
    split=[sum(x.face_usd for x in w if (x.group==t.B)==pair_slot) for pair_slot in (False,True)]
    cost=(split[0]*(1-base)+split[1]*(1-pair))*RATE
    if abs(z['cost']-cost)>1e-6:
        raise ArithmeticError('fee mismatch')
    net=[v-extra for v in z['net']]
    outcomes=[(MIX[g]/20,book[title][2]*s.C.sell-s.C.fixed-cost-extra)
              for g,(_,_,names) in s.groups(book).items() if g in MIX for title in names]
    if abs(sum(w*v for w,v in outcomes)-net[1])>1e-6:
        raise ArithmeticError('third-order payoff mismatch')
    return dict(loss_probability3=sum(weight for weight,x in outcomes if x<0),
                worst3=min(v for _,v in outcomes),best3=max(v for _,v in outcomes),
                buy=cost,eight=split[0]*(1-base)*RATE,two=split[1]*(1-pair)*RATE,
                face=split,net=net,sources=z['sources'],materials=z['materials'],
                normalized_mean=z['mean'],room=z['room'],pass3=net[0]>=1 and net[1]>1e-7,
                pass4=net[0]>=1 and net[1]>1e-7 and net[2]>=0),w


def _drop(states):
    # Fewer wear units and lower cost dominate only for the relaxed lower edge.
    best=math.inf
    for upper,bill,chosen in sorted(states,key=lambda x:x[:2]):
        if bill<best:
            best=bill
            yield upper,bill,chosen


def _block(rows,k):
    slots=[[(0.,0.,())]]+[[] for _ in range(k)]
    for x in sorted(rows,key=lambda q:q.face_usd):
        for j in range(k,0,-1):
            take=[(w+x.wear+x.uncertainty,b+x.face_usd,picks+(x,))
                  for w,b,picks in slots[j-1]]
            slots[j]=list(_drop(slots[j]+take))
    return slots[k]


class Base:
    """Reusable eight-slot index. Each pair is checked at both wear edges."""
    def __init__(self,rows,book,extra=0.):
        if (not 0<=extra<1e5 or list(s.conflicts(rows)) or
                any(x.marked or x.group not in MIX or x.venue!='proxy' or
                    x.day!=t.LATE or not 0<x.face_usd<1e6 or
                    not 0<=x.wear-x.uncertainty<=x.wear+x.uncertainty<=1 for x in rows)):
            raise ValueError('distinct, dated, measured offers required')
        self.book=book
        self.rows=[x for x in rows if x.group!=t.B]
        self.partners=[x for x in rows if x.group==t.B]
        self.lo,self.hi,inc=t.bounds(MIX,book)
        self.cap=[(min(inc[0]-1.,inc[1],q)-extra)/RATE for q in inc[1:]]
        states=[(0.,0.,())]
        for g,k in MIX.items():
            if g==t.B:
                continue
            group=_block([x for x in self.rows if x.group==g],k)
            states=list(_drop((w+v,a+b,picks+sub) for
                       (w,a,picks),(v,b,sub) in product(states,group)))
        self.states=states
        self.edge=[w for w,_,_ in states]
        self.fallbacks=0

    def lookup(self,u,err=0.):
        """u is the sum of normalized wear of two Breakout items."""
        if not 0<=u-err<=u+err<=2:
            raise ValueError('wear sum')
        idx=bisect_right(self.edge,10*self.hi-u-err-EPS)-1
        if idx<0:
            return None
        _,face,chosen=self.states[idx]
        if sum(x.wear-x.uncertainty for x in chosen)+u-err>=10*self.lo:
            return face,chosen
        # A dominated row may be the only way to reach the minimum. Solve
        # the original eight-row integer problem when the relaxation fails.
        self.fallbacks+=1
        n=len(self.rows)
        a=[[float(x.group==g) for x in self.rows] for g in MIX if g!=t.B]
        q=[k for g,k in MIX.items() if g!=t.B]
        a.extend([[1e4*(x.wear+sign*x.uncertainty) for x in self.rows] for sign in (-1,1)])
        result=milp([x.face_usd for x in self.rows],integrality=1,
              bounds=Bounds(np.zeros(n),np.ones(n)),
              constraints=LinearConstraint(a,q+[1e4*(10*self.lo-u+err),-np.inf],
                                             q+[np.inf,1e4*(10*self.hi-u-err-EPS)]),
              options={'mip_rel_gap':0.})
        if result.status==2:
            return None
        if result.status or abs(result.fun-result.mip_dual_bound)>1e-6:
            raise ArithmeticError('open bound')
        picks=tuple(x for x,v in zip(self.rows,result.x) if v>.5)
        if (len(picks)!=8 or sum(x.wear-x.uncertainty for x in picks)+u-err<10*self.lo-1e-10 or
                sum(x.wear+x.uncertainty for x in picks)+u+err>=10*self.hi):
            raise ArithmeticError('outside wear budget')
        return sum(x.face_usd for x in picks),picks

    def ceilings(self,u,err=0.):
        """Conservative cent limits at current base prices. Negative = no budget."""
        r=self.lookup(u,err)
        if not r:
            return None
        return [math.floor((v-r[0]-1e-7)*100)/100 for v in self.cap]

    def single_limits(self,wear,err,base_cut=0.):
        """A new Fowl Play at this wear, with every possible listed partner.
        For this skin normalized and raw wear coincide. Treat intersecting
        displayed intervals as potential copies. No hypothetical price or
        discount is assigned to either member of the pair.
        """
        if (not 0<=err or not 0<=wear-err<=wear+err<=1 or not 0<=base_cut<1 or
                any(abs(y.raw-y.wear)>EPS or abs(y.err-y.uncertainty)>EPS
                    for y in self.partners)):
            raise ValueError('Fowl Play wear or base scenario')
        best=math.inf
        for y in self.partners:
            if abs(y.raw-wear)<=err+y.err+EPS:
                continue
            picks=self.lookup(wear+y.wear,err+y.uncertainty)
            if picks:
                best=min(best,picks[0]*(1-base_cut)+y.face_usd)
        if not math.isfinite(best):
            return None
        return [math.floor((v-best-1e-7)*100)/100 for v in self.cap]


def reverse(rows,book,extra=0.):
    index=Base(rows,book,extra)
    pairs=[x for x in rows if x.group==t.B]
    cases=[]
    for x,y in combinations(pairs,2):
        q=index.lookup(x.wear+y.wear,x.uncertainty+y.uncertainty)
        if q:
            cases.append((q[0],x.face_usd+y.face_usd,max(x.face_usd,y.face_usd)))
    if not cases:
        return dict(state='no feasible pair')
    # New-item limits are conditional filters. No item is added to the panel.
    fallbacks=index.fallbacks
    screening=[dict(raw=u,as_seen=index.single_limits(u,.00011),
                    base6_only=index.single_limits(u,.00011,.06))
               for u in (.06,.10,.16,.19,.22,.27,.31,.36,.40,.43,.50,.65)]
    # Thresholds are minima over all feasible pairs, not a discount on the
    # winning price of a different basket.
    return dict(breakout_rows=len(pairs),pairs=math.comb(len(pairs),2),feasible=len(cases),
        states=len(index.states),fallbacks=fallbacks,
        single_wear_radius=.00011,single_face_usd=screening,
        minimum_buy=min(a+b for a,b,_ in cases)*RATE,
        one_cut=[min((a+b-v)/big for a,b,big in cases) for v in index.cap],
        two_cut=[min((a+b-v)/b for a,b,_ in cases) for v in index.cap],
        eight_cut_given_pair20=[min((a+.8*b-v)/a for a,b,_ in cases) for v in index.cap],
        pair_cut_given_eight6=[min((.94*a+b-v)/b for a,b,_ in cases) for v in index.cap],
        pass_count=[sum(a+b<v-1e-7 for a,b,_ in cases) for v in index.cap],
        examples=[dict(wear_sum=u,pair_face_usd=index.ceilings(u))
                  for u in (.20,.30,.40,.50,.60,.63,.65,.70,.75,.80,.90,1.)])


def any_deal(rows,book,slots,rank,extra=0.):
    """Threshold with any one or two items repriced, all remaining at face.
    With fixed collection counts and one grade per exit, proceeds are constant.
    Verify a root of the maximum margin, recomputing picks at each trial.
    """
    if slots not in (1,2) or rank not in (3,4):
        raise ValueError('slots or rank')
    rate=.20
    for _ in range(24):
        run=audit.f.find(rows,book,slots,cut=rate,rank=rank,force=MIX)
        if not run:
            return dict(state='unavailable')
        z,_=run
        margin=min(z['net'][1]-1.,z['net'][rank-1])-extra
        if abs(margin)<1.e-7:
            return dict(state='boundary',cut=rate,selected=z['special'])
        if rate>=1-1e-9 and margin<0:
            return dict(state='insufficient')
        rate=min(1-1e-9,rate-margin/(RATE*z['special_face']))
        if rate<=0:
            return dict(state='no cut needed')
    raise ArithmeticError('no verified threshold')


def optimistic(rows,floors,book,limit,repeat=10,extra=0.):
    """Relaxation, never an executable basket. Give any unknown quote its
    entire grade interval. Drop all identity conflicts for these new quotes.
    Allow the same floor up to its reported stock, subject to repeat and limit.
    """
    if (type(limit)!=int or type(repeat)!=int or not 0<=limit<=10 or not 1<=repeat<=10
            or list(s.conflicts(rows)) or not 0<=extra<1e5):
        raise ValueError('panel or limits')
    lo,hi,income=t.bounds(MIX,book)
    n=len(rows)
    lots=rows+floors
    lower=[x.wear-x.uncertainty for x in rows]+[x.low for x in floors]
    upper=[x.wear+x.uncertainty for x in rows]+[x.high for x in floors]
    matrix=[[float(x.group==g) for x in lots] for g in MIX]
    matrix.extend([lower,upper,[0]*n+[1]*len(floors)])
    price=[x.face_usd for x in rows]+[x.price for x in floors]
    ub=[1]*n+[min(repeat,x.count) for x in floors]
    rhs=list(MIX.values())
    res=milp(price,integrality=1,bounds=Bounds(np.zeros(len(lots)),ub),
             constraints=LinearConstraint(matrix,rhs+[0,lo*10,0],rhs+[hi*10,10,limit]),
             options={'mip_rel_gap':0.})
    if res.status==2:
        return None
    if res.status or abs(res.fun-res.mip_dual_bound)>1e-6:
        raise ArithmeticError('floor relaxation gap')
    bill=res.fun*RATE
    return dict(buy_lower=bill,net_upper=[q-bill-extra for q in income],
                fantasy_slots=int(round(sum(res.x[n:]))))


def removal(rows,chosen,book,extra):
    result=[]
    for x in chosen:
        pool=[q for q in rows if not q.overlaps(x)]
        raw,_=scenario(pool,book,extra=extra)
        # Only a discounted Fowl Play surviving the loss retains its 20% cut.
        # A cheaper replacement at the original discount is not assumed.
        original=[y for y in chosen if y.group==t.B and not y.overlaps(x)]
        def discounted(y):
            r=.8 if y in original else (1. if y.group==t.B else .94)
            return replace(y,face=y.face*r,face_usd=y.face_usd*r)
        stress,_=scenario([discounted(y) for y in pool],book,extra=extra)
        result.append(dict(title=x.title,source=x.source,raw_after=raw and raw['buy'],
                           simulated_after=stress and stress['net']))
    return result


def research(data,prior,first,second,groups,schema,refs):
    wallet,_,orders,stats=audit.prepare(data)
    extra=stats['extra']
    stress=audit.adverse(orders,s.rv.validate(prior,True))
    a,la=read_panel(first,groups,schema)
    b,lb=read_panel(second,groups,schema)
    shared,panel,counts=intersection(a,b)
    restricted=c.i.unique_to([x for x in shared if x.source!='CSMoney'],[])[0]
    actual,chosen=scenario(panel,stress,extra=extra)
    if not chosen:
        raise ValueError('no complete reference')
    trial,deals=scenario(panel,stress,pair=.20,base=.06,extra=extra)
    out=dict(units='USD. Public purchase bill excludes fixed exit fee already charged to receipts.',
             wallet_pulse_including_fixed=audit.wallet(wallet,orders,extra,MIX),
             order_stats=stats,stress_receipts=t.bounds(MIX,stress)[2],
             observations=[len(first),len(second)],excluded_locked=[la,lb],
             common_titles_sites_wear=counts,common_sources=dict(Counter(x.source for x in shared)),
             new_single_panel=scenario(c.i.unique_to(list(a.values()),[])[0],stress,extra=extra)[0],
             no_csmoney=scenario(restricted,stress,extra=extra)[0],matched=actual,
             reverse=reverse(panel,stress,extra),simulated_20_6=trial,
             simulated_pair_only=scenario(panel,stress,pair=.20,extra=extra)[0],
             simulated_eight_only=scenario(panel,stress,base=.06,extra=extra)[0])
    if abs(out['reverse']['minimum_buy']-actual['buy'])>1e-6:
        raise ArithmeticError('independent MILP and index disagree')
    # Same two breakouts to isolate base-material savings.
    pair=[x for x in chosen if x.group==t.B]
    out['no_csmoney_base_same_pair']=scenario(
        [x for x in restricted if x.group!=t.B],stress,extra=extra,forced=pair)[0]
    out['any_material']={n:{j:any_deal(panel,stress,n,j,extra) for j in (3,4)} for n in (1,2)}
    out['removal']=removal(panel,deals,stress,extra)
    out['simulated_20_6_csmoney_surcharge']={}
    for pct in (1,2,3):
        r=1+pct/100
        shocked=[replace(x,face=x.face*r,face_usd=x.face_usd*r)
                 if x.source=='CSMoney' else x for x in shared]
        out['simulated_20_6_csmoney_surcharge'][pct]=scenario(
            c.i.unique_to(shocked,[])[0],stress,base=.06,pair=.20,extra=extra)[0]['net']
    floors=c.markets(refs,groups,schema)
    out['indicative_only']=dict(count=len(floors),sites=len({x.source for x in floors}),
        best_case_by_slots=[optimistic(panel,floors,stress,n,extra=extra) for n in range(11)],
        one_per_offer=optimistic(panel,floors,stress,10,repeat=1,extra=extra),
        breakout_only=optimistic(panel,[x for x in floors if x.group==t.B],stress,2,extra=extra))
    return out


if __name__=='__main__':
    if len(sys.argv)!=7:
        raise SystemExit('reverse1612.py ARCHIVE PULSE DEPTH FIRST_JSONL SECOND_JSONL MINIMUMS')
    def read(path):
        return json.loads(Path(path).read_text(encoding='utf-8-sig'))
    def lines(path):
        return [json.loads(y) for y in Path(path).read_text(encoding='utf-8-sig').splitlines() if y]
    archive,pulse,depth,first,second,mins=sys.argv[1:]
    baseline=s.rv.ds.prepare(Path(archive),'D','Cla_ST')
    schema=baseline[-1]
    # Item groups from the archived collection tables.
    groups={x.rsplit(' (',1)[0]:g for g in MIX for _,_,_,x in baseline[0][g]}
    result=research(read(pulse),read(depth),lines(first),lines(second),groups,schema,read(mins))
    print(json.dumps(audit.rounded(result),indent=2,ensure_ascii=False,allow_nan=False))
