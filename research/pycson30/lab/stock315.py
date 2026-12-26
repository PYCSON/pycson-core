"""Conditional inventory screens. No trading and no reuse of stale offers as real stock."""
from collections import Counter
from dataclasses import replace
from pathlib import Path
from zipfile import ZipFile
import argparse
import json
import math
import struct
import p90_315 as pg
import replay315
from reverse315 import C, L, GROUPS, exits, OUTPUTS, validate, ds, ind

CARRY = ds.cs.CARRY
FX = 6.70726068
CN = {'F':('Danger Zone','StatTrak™ MP5-SD | Phosphor',.8,.15,.38),
      'B':('Danger Zone','StatTrak™ MP5-SD | Phosphor',.8,.45,.8),
      'G':('Gallery','StatTrak™ UMP-45 | Neo-Noir',1.,.45,1.)}


def panel(root, tag):
    version = '313' if tag=='D' else '312'
    with ZipFile(root/f'PYCSON_{version}_replay.zip') as z:
        stamps = json.loads(ds.cs.s.ab.read_member(z,f'PYCSON_{version}_replay/lab/pair312{tag}.gz'))
    times = [pg.instant(a['t']) for a in stamps['wx'].values()] + [a['ts'] for a in stamps['market']]
    rows, ex, _, limits = ds.prepare(root,tag,'Cla_ST')
    subset = exits(OUTPUTS)
    if any(set(ex[g])!=set(v) for g,v in subset.items()):
        raise ValueError('inconsistent exit range')
    data = {}
    for g in GROUPS | {'Danger Zone','Gallery'}:
        for u,v,w,n in rows[g]:
            base = n.rsplit(' (',1)[0]
            a,h = limits[base]
            k = base,struct.pack('>f',a+w*(h-a))
            if k in data:
                raise ValueError('duplicate identity')
            data[k] = u,v,w,n,g
    return data,min(times),max(times)


def collapse(panels):
    """Optimistic single-use envelope. The time and platform minima are
    unattainable in general. A negative result can reject a hypothesis."""
    best = {}
    seen = Counter()
    for frame in panels:
        seen.update(frame.keys())
        for k,(w,m,u,n,g) in frame.items():
            x,y,z,t,h = best.get(k,(math.inf,math.inf,u,n,g))
            if n!=t or h!=g or abs(z-u)>1.e-7:
                raise ValueError('inconsistent float across panels')
            best[k] = min(x,w),min(y,m),u,n,g
    return best,dict(Counter(seen.values()))


def offers(pool, site):
    out = []
    for k,(w,m,u,n,g) in pool.items():
        price = {'W':w,'Market':m,'relaxed':min(w,m)}[site]
        if math.isfinite(price):
            out.append(L.ro.Row(g,(n,k),price,u))
    return out


def matched(panels, cny_rows, fx):
    """Use only repeated matches across all panels. Aggregate by exact title and
    binary32 wear. A signature is not proof of asset identity or settlement."""
    pg.number(fx)
    quotes = {}
    for label,store,cny,wear in cny_rows:
        pg.number(cny)
        g,name,h,lo,hi = CN[label]
        raw = struct.pack('>f',wear)
        if not lo<=struct.unpack('>f',raw)[0]<hi:
            raise ValueError('incorrect grade')
        k = name,raw
        quotes[k] = min((cny,store),quotes.get(k,(math.inf,'')))
    keys = [k for k in quotes if all(k in panel and math.isfinite(panel[k][0]) for panel in panels)]
    if not keys:
        raise ValueError('unmatched')
    sums = [sum(p[k][0] for k in keys) for p in panels]
    bill = sum(quotes[k][0] for k in keys)
    usd = min(sums)
    return dict(rows=len(cny_rows), unique=len(quotes), matched=len(keys),
                counts=dict(Counter(k[0] for k in keys)),venues=dict(Counter(quotes[k][1] for k in keys)),
                wx=sums,cny=bill,fx=fx,zero_fee_parity=bill/usd,
                raw_delta=1-bill/fx/usd, funded_delta=1-bill/fx/usd/1.039)


def cash_overlay(root, prior, cny_rows, fx):
    """Historical side check only. Reuse the last 3.9 observation as a unit.
    W lower-cost relaxation must reproduce the exact mixed fees on its winner.
    Check a fully local basket separately. No screenshots are carried to B."""
    with ZipFile(root/'PYCSON_313_replay.zip') as z:
        schema = json.loads(ds.cs.s.ab.read_member(z,'PYCSON_313_replay/app/schema.json'))
    sample = max(prior['samples'],key=lambda x:pg.instant(x['utc']))
    items,ex,b,_ = L.unpack(sample,schema)
    w = {r.key:r for r in items if r.group not in ind.EXCLUDE}
    cn = {}
    for label,store,price,wear in cny_rows:
        g,name,h,lo,hi = CN[label]
        k = name,struct.pack('>f',wear)
        u = struct.unpack('>f',k[1])[0]
        if not lo<=u<hi:
            raise ValueError('grade')
        amount = pg.number(price)/pg.number(fx)/1.039
        if k not in cn or cn[k].price>amount:
            cn[k] = L.ro.Row(g,k,amount,u/h)
    all_rows = {**w,**{k:r for k,r in cn.items() if k not in w or r.price<w[k].price}}
    def solve(pool,local_only=False):
        rows = [L.ro.Row(r.group,(k,'cn' if cn.get(k) is r else 'w'),r.price,r.wear)
                for k,r in pool.items()]
        rate = replace(C,site=0 if local_only else C.site,min_in=0)
        plan = L.solve(rows,ex,b,3,True,basis=rate,max_per=10)
        if not plan:
            return None
        local = [cn[k] for k in plan['inputs'] if cn.get(k) is pool[k]]
        paid = sum(r.price*1.039 for r in local)
        foreign = plan['ask']-paid/1.039
        if not local_only and foreign<5-1e-7:
            raise ArithmeticError('residual relaxation not tight')
        actual = C.cost([] if local_only else [foreign])+paid*CARRY
        if abs(actual-plan['cost'])>1e-6:
            raise ArithmeticError('funding mismatch')
        return dict(mix=plan['mix'], local=len(local),cost=actual,net=plan['net'],peak=plan['peak'])
    return dict(before=solve(w),after=solve(all_rows),local_only=solve(cn,True))


def p90_transfer(rows, book, factor):
    """Independent six-plus-four decomposition. Only for these archived B menus."""
    prices = pg.group_rows(rows)[pg.G]
    if len(prices)<6 or sum(sorted(w for w,p in prices)[:6])<1.60:
        raise ValueError('six-unit lower bound needs a different solver')
    curve = pg.policies(rows,book)
    choices = []
    for norm,mills in pg.frontier(prices,6)[6]:
        avg = norm/8
        value,plan = pg.evaluate(curve,avg)
        if not plan:
            continue
        bill = mills/1000*factor
        net = value-bill*CARRY
        choices.append(dict(mean_raw=avg,assumed_bill=bill,reference=mills/1000,
                            support=plan['ask'],counts=plan['counts'],end_raw=plan['end'],
                            net=net,seven_extra=net-bill*.05*7/365,
                            q3_down_one=net-plan['returns'][1]*.01))
    return max(choices,key=lambda x:x['net'])


def scenarios(data, book, fraction):
    """Conditional substitute suppliers price matched units at a common fraction
    of W variable cost. A k-slot relaxation is tight if >=5 remains on W."""
    if not 0<=fraction<1:
        raise ValueError('substitution factor')
    ex = exits(OUTPUTS)
    out = {}
    for k in (0,2,4,6,8,10):
        rate = replace(C,min_in=0,site=0 if k==10 else C.site)
        z = L.solve(data,ex,book,3,True,k,fraction,basis=rate,max_per=10,detail=True)
        if not z:
            raise ArithmeticError('missing depth or no feasible basket')
        rest = z['ask']-z['eligible']
        if k!=10 and rest<5-1e-6:
            raise ArithmeticError('check minimum funding before using bound')
        price = z['eligible']*1.039*(1-fraction)
        cost = C.cost([rest] if k<10 else [])+price*CARRY
        if abs(z['cost']-cost)>1e-6:
            raise ArithmeticError('ledger')
        out[k] = dict(mix=z['mix'],inputs=z['inputs'],shifted=dict(Counter(n for n,_ in z['discounted'])),
                      nominal=z['ask'],replaced=z['eligible'],delivered=price,rest=rest,
                      cost=cost,net=z['net'],mean=z['mean'],peak=z['peak'])
    return out


def run(root,d,cny,prior,fx=FX):
    book = validate(d,True)
    snapshots = [panel(root,t) for t in 'ABCD']
    if any(x[2]>=y[1] for x,y in zip(snapshots,snapshots[1:])):
        raise ValueError('chronology')
    full = [s[0] for s in snapshots]
    match = matched(full,cny,fx)
    side = cash_overlay(root,prior,cny,fx)
    panels = [{k:v for k,v in a.items() if v[-1] in GROUPS} for a in full]
    combined,seen = collapse(panels)
    ex = exits(OUTPUTS)
    scenario = scenarios(offers(combined,'W'),book,match['funded_delta'])
    baseline = {}
    for tag in ('W','Market','relaxed'):
        items = offers(combined,tag)
        z = L.solve(items,ex,book,3,basis=C,max_per=10)
        baseline[tag] = dict(count=len(items),ask=z['ask'],net=z['net'],mix=z['mix'])
    original = replay315.data(root,'fowl','D')['rows']
    bq = {n:book[n] for n in pg.B['outputs']}
    curves = pg.policies(original,bq)
    measured = p90_transfer(original,bq,1-match['raw_delta'])
    return dict(scope='cross_time_upper_and_hypotheses',eligible_for_review=False,
                span=snapshots[-1][-1]-snapshots[0][1],first_to_last_w=max(
                    pg.instant(x['t']) for x in meta_w(root,'D'))-min(pg.instant(x['t']) for x in meta_w(root,'A')),
                appearances=seen,stock=len(combined),vs_last=len(combined)-len(panels[-1]),
                better_prices=sum(k in panels[-1] and v[0]<panels[-1][k][0] for k,v in combined.items()),
                sites=baseline,mixed_upper=baseline['relaxed']['net'][2]-C.site,
                matches=match,side=side,hypothetical=scenario,curve_points=len(curves),last_six=measured),curves


def meta_w(root, tag):
    v='313' if tag=='D' else '312'
    with ZipFile(root/f'PYCSON_{v}_replay.zip') as z:
        return json.loads(ds.cs.s.ab.read_member(z,f'PYCSON_{v}_replay/lab/pair312{tag}.gz'))['wx'].values()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for n in ('root','depth','prices','legacy'):
        parser.add_argument(n,type=Path)
    args=parser.parse_args()
    def read(p):
        return json.loads(p.read_text(encoding='utf-8-sig'))
    result,_=run(args.root,read(args.depth),read(args.prices),read(args.legacy))
    print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
