"""Fixed Dreams 5 / Breakout 3 / Glove 2 diagnostics, entirely offline.
Price-only rows and third-party sales never enter the observed two-pass path.
"""
from collections import Counter
from dataclasses import replace
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
import json
import math
from pathlib import Path
import sys

import capture315 as cap
import intake315 as intake
import pulse315 as pulse
import numpy as np
from scipy.optimize import milp, Bounds, LinearConstraint
from scipy.sparse import coo_matrix

s = intake.s
MIX = {'Dreams & Nightmares': 5, 'Breakout': 3, 'Glove': 2}
WEIGHTS = {n:MIX[g]/20 for n,(g,*_) in pulse.P['outputs'].items() if g in MIX}
D = Decimal
READ_DAY = intake.dt.date(2026,12,26)


def leg_values(book, rank):
    """Fixed seller charge is paid once for the realized outcome, not six times."""
    if rank not in (1,2,3,4):
        raise ValueError('rank')
    if any(len(book.get(n,()))<rank for n in WEIGHTS):
        return None
    return {n:s.C.sell*book[n][rank-1]-s.C.fixed for n in WEIGHTS}


def weighted(values):
    if values is None or any(values.get(n) is None for n in WEIGHTS):
        return None
    return sum(w*values[n] for n,w in WEIGHTS.items())


def domestic_net(yuan, fx, fx_loss=.01, sale_rate=0.):
    """One outcome withdrawn. All amounts CNY before conversion."""
    y, rate, loss, sale = map(lambda x:D(str(x)),(yuan,fx,fx_loss,sale_rate))
    if not (y>=0 and rate>0 and 0<=loss<1 and 0<=sale<1):
        raise ValueError('fees')
    balance=(y*(1-sale)).quantize(D('.01'),rounding=ROUND_FLOOR)
    fee=max(D(2),(balance/100).to_integral_value(rounding=ROUND_CEILING))
    return float(max(D(0),balance-fee)*(1-loss)/rate)


def exit_hypothesis(top_usd,fx,drop=0.,sale=0.):
    """Top quotes are already USD estimates. This is a conversion scenario,
    not an observation of the exchange rate, an executable bid or depth."""
    if not 0<=drop<1 or set(top_usd)!=set(WEIGHTS):
        raise ValueError('missing output or bad scenario')
    return {n:domestic_net(D(str(v))*D(str(fx))*(1-D(str(drop))),fx,sale_rate=sale)
            for n,v in top_usd.items()}


def blended(book, one, rank):
    """One hypothetically independent, unfiltered bid per skin, at most.
    No promotion of the same highest price to multiple slots."""
    if rank not in (2,3,4) or not set(one)<=set(WEIGHTS):
        raise ValueError('rank or book')
    out={}
    for n in WEIGHTS:
        bids=[s.C.sell*p-s.C.fixed for p in book.get(n,())]
        if n in one:
            bids.append(one[n])
        out[n]=sorted(bids,reverse=True)[rank-1] if len(bids)>=rank else None
    return weighted(out)


def accounts(cost, book, extra=0.):
    q=[]
    for rank in (1,2,3,4):
        net=weighted(leg_values(book,rank))
        q.append(None if net is None else net-cost-extra)
    return q


def pulse_case(d):
    """Reuses the signature-filtered double observation. No other file, no backfill."""
    meta=pulse.verify(d)
    if meta['screen']:
        return dict(state='screen_only',reason=d['reason'])
    book,known=pulse.book_state(d['book'],d['known'])
    if not any(all(z[g]==n for g,n in MIX.items()) for z,*_ in pulse.routes(book)):
        return dict(state='depth_or_concentration')
    rows=[s.Lot(x.skin,pulse.group_of(x),x.site,x.price/1000,x.norm/pulse.e.UNIT,0.,x.raw)
          for x in pulse.prices(d['rows']) if pulse.group_of(x) in MIX]
    result=s.solve(rows,book,forced=MIX)
    if not result:
        return dict(state='no_basket')
    z,chosen=result
    check=s.inspect(chosen,book)
    procurement=check['cost']-s.C.fixed
    extra=meta['extra']
    q=accounts(procurement,book,extra)
    if abs(q[2]-(z['net'][2]-extra))>1.e-6:
        raise ArithmeticError('cash mismatch')
    distinct=accounts(procurement,known,extra)
    return dict(state='double',procurement=procurement,extra=extra,net=q,known=distinct,
                cost=check['cost']+extra,room=check['room'],peak=check['peak'],
                sites=check['sites'],materials=check['materials'])


def supplement(pool, locked, book, bands=(), max_unverified=0, repeat=False):
    """Min-cost complement with exact quantities, no duplicated float and a single
    common output interval. Each band is (title, group, charged cost, low, high,
    count). It permits selecting any normalized wear in that interval. This is an
    optimistic relaxation even at one unit. Zero capacity gives exact observed rows.
    """
    if any(o.venue!='proxy' or o.marked for o in pool) or any(
            not o.marked or o.venue!='public' for o in locked):
        raise ValueError('wrong side')
    if len(locked)>2 or type(max_unverified)!=int or not 0<=max_unverified<=10:
        raise ValueError('capacity')
    if any(o.group not in MIX for o in locked) or list(s.conflicts(locked)):
        raise ValueError('anchors')
    need=Counter(MIX)
    need.subtract(o.group for o in locked)
    space=s.groups(book)
    lo=max(space[g][0] for g in MIX)*10
    hi=min(space[g][1] for g in MIX)*10
    rows=[v for v in pool if need[v.group]>0 and not any(x.overlaps(v) for x in locked)]
    if not rows and not bands:
        return None
    n=len(rows)
    b=list(bands)
    for _,g,c,f,t,u in b:
        if (g not in MIX or not 0<=f<=t<=1 or not .001<=c<=1e5 or
                type(u)!=int or u<1):
            raise ValueError('bad band')
    entries=[(v.title,v.group,s.unit(v,0.,0),v.wear-v.uncertainty,
              v.wear+v.uncertainty,1) for v in rows]+b
    A,L,H=[],[],[]
    def add(pairs,low=-math.inf,high=math.inf):
        A.extend((len(L),j,x) for j,x in pairs if x)
        L.append(low)
        H.append(high)
    for g,k in need.items():
        add(((j,1) for j,o in enumerate(entries) if o[1]==g),k,k)
    for ids in s.conflicts(rows):
        add(((j,1) for j in ids),high=1)
    add(((j,1) for j in range(n,len(entries))),high=max_unverified)
    # Decision floats may be chosen anywhere in quoted intervals. Real rows
    # must pass at both tolerance endpoints. The total anchored uncertainty
    # is strictly smaller than the available common window.
    add(((j,1e4*(o[3] if j<n else o[4])) for j,o in enumerate(entries)),
        low=1e4*(lo-sum(o.wear-o.uncertainty for o in locked)))
    add(((j,1e4*(o[4] if j<n else o[3])) for j,o in enumerate(entries)),
        high=1e4*(hi-sum(o.wear+o.uncertainty for o in locked))-1e-5)
    if (sum(x.uncertainty for x in locked)+sum(sorted(
            (x.uncertainty for x in rows),reverse=True)[:10]))*2>=hi-lo:
        raise ValueError('wear uncertainty')
    r,c,v=zip(*A)
    upper=[1 if not repeat else o[5] for o in entries]
    sol=milp([o[2] for o in entries],integrality=np.ones(len(entries)),
             bounds=Bounds(0,upper),options=dict(mip_rel_gap=0.,time_limit=30.),
             constraints=LinearConstraint(coo_matrix((v,(r,c)),shape=(len(L),len(entries))).tocsc(),L,H))
    if sol.status==2:
        return None
    if not sol.success:
        raise ArithmeticError(sol.message)
    selected=[j for j,count in enumerate(sol.x) for _ in range(round(count))]
    picked=[rows[i] for i in selected if i<n]
    menu=[entries[i] for i in selected if i>=n]
    if Counter(entries[i][1] for i in selected)!=need or len(menu)>max_unverified:
        raise ArithmeticError('quantities')
    margin=hi-sum(o.wear+o.uncertainty for o in picked+locked)-sum(o[3] for o in menu)
    if (margin<=0 or sum(o.wear-o.uncertainty for o in picked+locked)+
            sum(o[4] for o in menu)<lo-1e-10 or list(s.conflicts(picked+locked))):
        raise ArithmeticError('interval')
    held=sum(s.unit(o,.028,0) for o in locked)
    rest=sum(entries[i][2] for i in selected)
    q=accounts(held+rest,book)
    if not menu:
        alt=s.inspect(picked+locked,book,.028)
        if abs(alt['net'][2]-q[2])>1.e-6:
            raise ArithmeticError('independent check')
    return dict(held=held,rest=rest,paid=held+rest,net=q,headroom=margin,
                relaxed=dict(Counter(o[0] for o in menu)),
                blocks={g:sum(entries[i][2] for i in selected if entries[i][1]==g) for g in MIX},
                basket=dict(Counter(entries[i][0] for i in selected)))


def observations(evidence, groups, schema):
    """No imputation of a sale date. Read-time is metadata for the offer pool only."""
    feed=[]
    for title,raw,price,source in evidence['feed']:
        if source not in {'LIS','Skin.Land','Aim','SIH','buycs2','haloskins'}:
            raise ValueError('unexpected site')
        v=read_row(title,raw,price,groups,schema)
        feed.append(replace(v,source=source))
    sold=[]
    for title,raw,price in evidence['sold']:
        v=read_row(title,raw,price,groups,schema)
        sold.append(replace(v,source='undated',day=None,marked=True,venue='public',
                            face=price*intake.r.carry(7)/s.HOLD))
    bands=[]
    for title,site,count,price in evidence['bands']:
        name,k=title.rsplit(' (',1)
        if not title.endswith(')') or not name.startswith('StatTrak™ ') or not site:
            raise ValueError('title')
        j=s.rv.L.ro.GRADES.index(k[:-1])
        a,h=schema[name]
        low,high=s.rv.L.ro.EDGES[j:j+2]
        bands.append((title,groups[name],float(price)*1.02*s.HOLD,
                      max(0.,(low-a)/(h-a)),min(1.,(high-a)/(h-a)),int(count)))
    if len({v[0] for v in bands})!=len(bands):
        raise ValueError('repeat price floor')
    return feed,sold,bands


def read_row(title,raw,price,groups,schema):
    import re
    if (not isinstance(raw,str) or not re.fullmatch(r'0\.[0-9]{5,17}',raw)
            or type(price) not in (int,float) or not .001<=price<=1e6):
        raise ValueError('quote')
    name,g=title.rsplit(' (',1)
    if not name.startswith('StatTrak™ ') or not g.endswith(')') or groups[name] not in MIX:
        raise ValueError('item')
    j=s.rv.L.ro.GRADES.index(g[:-1])
    m,h=schema[name]
    a,b=s.rv.L.ro.EDGES[j:j+2]
    v=float(raw)
    er=max(s.TOL,10.**(2-len(raw))) if len(raw)>=9 else 10.**(2-len(raw))+s.TOL
    if v-er<max(a,m) or v+er>=min(b,h):
        raise ValueError('grade')
    return intake.Incoming(title,groups[name],'proxy',price*1.02,(v-m)/(h-m),
                           er/(h-m),v,er,False,'quote',READ_DAY,price)


def research(old,schema,book,base,offers,new,prior,evidence):
    """Keep the strict new-only result distinct from relaxing price or time."""
    groups={v.name:v.group for v in old}
    feed,sold,bands=observations(evidence,groups,schema)
    extra,ask_stats=intake.unique_to(feed,base+offers)
    undated,sale_stats=intake.unique_to(sold,base+offers+feed+prior)
    pool=[o for o in base+new+extra if o.venue=='proxy' and o.group in MIX]
    original=[x for x in cap.select([v for v in old if v.venue in s.WALLETS],prior)
              if 'Melondrama' in x.title and x.face_usd==4.]
    if len(original)!=2:
        raise ValueError('reference pair unavailable')
    dated=[v for v in prior if v.group in MIX]
    def optimize(rows,sales,count):
        z,ten=intake.optimize(rows,sales,book,cap=count,forced=MIX)
        return z,[o for o in ten if o.marked]
    def subset(rows,sales,count):
        z,h=optimize(rows,sales,count)
        return dict(cash=z['cost']-s.C.fixed,net=z['q'],used=len(h))
    _,pair=optimize(pool,dated+undated,2)
    low=next(x for x in pair if x.source=='undated')
    if len(pair)!=2:
        raise ValueError('missing alternative')
    result=dict(asks=ask_stats,sales=sale_stats,size=len(pool),
        plain=subset(pool,[],0),dated=subset(pool,dated,2),
        cross_prices=subset(pool+feed,original,2),
        no_target=subset(pool,[x for x in dated+undated if x!=low],2),
        one=subset(pool,dated+undated,1))
    def minwear(title):
        return min(x.wear-x.uncertainty for x in pool if x.title==title)
    tight=[(t,g,c,minwear(t),hi,k) for t,g,c,_,hi,k in bands]
    for name,h in [('reference',original),('alternative',pair)]:
        row=result[name]={}
        for key,n,allow,quotes in [('actual',0,False,[]),('single',1,False,bands),
                                   ('two',2,False,bands),('per_grade',8,False,bands),
                                   ('repeat',8,True,bands),('seen_min',8,True,tight)]:
            row[key]=supplement(pool,h,book,quotes,n,allow)
        z=row['actual']
        row['break_even']=[max(0.,1-z['net'][1],-q)/z['rest'] if q is not None else None
                           for q in z['net'][2:4]]
        row['cases']={}
        for disc in [0,.04,.05,.0521,.06,.0708]:
            q=[None if net is None else net+disc*z['rest'] for net in z['net']]
            if name=='alternative':
                fresh,_=optimize([replace(x,face=x.face*(1-disc)) for x in pool],dated+undated,2)
                if abs(fresh['q'][2]-q[2])>1.e-6:
                    raise ArithmeticError('different pair at this rate')
            row['cases'][str(disc)]=q
    result['no_prior_relaxed']=supplement(pool,[],book,bands,10,True)['net']
    # Reoptimize the other eight for each candidate wear. The assumed
    # incoming P90 is never drawn from an undated or stale order book.
    dual=next(x for x in pair if x.source!='undated')
    if low.name!=s.P90 or 'Melondrama' not in dual.title:
        raise ValueError('different target pair')
    grid={}
    for raw in (.151,.17,.18,.20,.22,.23,.24,.247,.248,.25,.275,.30,.33,.375):
        candidate=replace(low,raw=raw,wear=raw/.75)
        best=supplement(pool,[dual,candidate],book)
        grid[str(raw)]=dict(rest=best['rest'],room=best['headroom'],blocks=best['blocks'])
    result['p90_grid']=grid
    uu=evidence['uu']
    if len(uu)!=len(WEIGHTS) or any(min(p,q)<=0 or not min(a,b)>=1
                                   for _,p,a,q,b in uu):
        raise ValueError('bid summaries')
    tops={n:min(p,q) for n,p,a,q,b in uu}
    fx=s.st.FX
    one=exit_hypothesis(tops,fx)
    result['exit']=dict(fx_assumed=fx,top_usd=weighted(tops),
        via_one=[blended(book,one,j) for j in (2,3,4)],
        net_receipts={str(d):weighted(exit_hypothesis(tops,fx,d)) for d in
                      [0,.01,.02,.03,.04,.05]},actual_depth=None,
        sell_one_percent=weighted(exit_hypothesis(tops,fx,sale=.01)))
    return result


def main():
    # Either a single, intact 3.15.2 pulse file or the six previous research
    # inputs plus one private evidence JSON. They cannot be combined.
    def read(p):
        return json.loads(Path(p).read_text(encoding='utf-8-sig'))
    if len(sys.argv)==2 and not sys.argv[1].startswith('-'):
        return pulse_case(read(sys.argv[1]))
    if len(sys.argv)!=8:
        sys.exit('focus315.py PULSE_JSON | ARCHIVE DEPTH LIS LAND ASKS SALES EVIDENCE')
    evidence=read(sys.argv.pop())
    return research(*intake.inputs()[:-1],evidence)


if __name__=='__main__':
    print(json.dumps(main(),ensure_ascii=False,indent=2,allow_nan=False))
