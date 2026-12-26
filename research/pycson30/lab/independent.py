"""Find the smallest one/two-item change with actual third-order depth.

Historical panels only. A counterfactual threshold never represents a fill.
"""
import argparse
from collections import defaultdict
from pathlib import Path
import json
import math
from zipfile import ZipFile

import costaudit as audit
import costbatch
import costscreen as cs
import reviewloop

l = cs.l
EXCLUDE=('Arabesque','Prisma 2','Shattered Web')
TOL = 1e-6


def panels(root,reports):
    """Add a different, older observation; do not recount bundled copies."""
    with ZipFile(root/'PYCSON_313_replay.zip') as z:
        schema=json.loads(cs.s.ab.read_member(z,'PYCSON_313_replay/app/schema.json'))
    with ZipFile(root/'PYCSON_3_9_Windows.zip') as z:
        old=json.loads(cs.s.ab.read_member(z,'PYCSON_3_9_Windows/old.gz'))
    if old['format']!='PYCSON32' or old['mode']!='mil':
        raise ValueError('unexpected archive')
    seen=set()
    def collect(raw,is_old=False):
        for panel in raw.get('samples') or [raw.get('sample',raw)]:
            kind=panel['format']
            key=(kind,panel.get('utc',''))
            if key in seen:
                raise ValueError('duplicate observation')
            seen.add(key)
            if kind=='PYCSON314.1':
                items,ex,bids,known=audit.unpack314(raw,schema)
            else:
                items,ex,bids,known=l.unpack(panel,schema)
            items=[x for x in items if x.group not in EXCLUDE]
            ex={g:z for g,z in ex.items() if g not in EXCLUDE}
            if len(items)!=len(set(x.key for x in items)):
                raise ValueError('duplicate signature')
            yield ('archive32' if is_old else kind), (items,ex,bids),known
    yield from collect(old,True)
    for path in sorted(reports,key=lambda p:p.name):
        yield from collect(json.loads(path.read_text(encoding='utf-8-sig')))


def pick(data, slots=0, discount=0., strict=False, limit=10, rate=cs.CARD):
    if len({r.key for r in data[0]})!=len(data[0]):
        raise ValueError('duplicate signature')
    out=l.solve(*data,k=3,strict=strict,coupons=slots,fraction=discount,
                max_per=limit,detail=True,basis=rate,without=EXCLUDE)
    if out is None:
        return None
    if set(out['mix']) & set(EXCLUDE) or max(out['mix'].values())>limit:
        raise ArithmeticError('invalid collection')
    amount=out['ask']-discount*out['eligible']
    for i in range(3):
        gross=sum(w*q[i] for w,q in out['depth'].values())
        if abs(gross*rate.sell-rate.cost([amount])-out['net'][i])>TOL:
            raise ArithmeticError('net mismatch')
    return out


def solve_cut(data,slots,strict,ceiling=1.,*,goal=0.):
    """Solve on real identities and reoptimize after each repricing.
    Given a successful basket, reduce the offered discount until that
    basket alone is at the specified net goal. Repeat on the new best basket.
    """
    if slots not in (1,2) or not 0 < ceiling <= 1 or not math.isfinite(goal):
        raise ValueError('invalid trial')
    discount=ceiling
    for _ in range(24):
        win=pick(data,slots,discount,strict)
        if win is None or win['score'] < goal-TOL:
            return None
        if discount==0 or win['score']<=goal+TOL:
            return dict(fraction=discount,original=win['eligible'],
                        new_total=win['eligible']*(1-discount),mix=win['mix'],
                        discounted=win['discounted'],inputs=win['inputs'],peak=win['peak'],
                        ranks=win['net'][:3],interval=win['interval'],mean=win['mean'])
        target=win['cost']+win['score']-goal
        if cs.CARD.cost([win['ask']])<=target:
            discount=0.
            continue
        low,high=0.,discount
        for _ in range(45):
            m=(low+high)/2
            if cs.CARD.cost([win['ask']-m*win['eligible']])>target:
                low=m
            else:
                high=m
        discount=high
    raise ArithmeticError('no threshold convergence')


def best_cut(blocks,slots,strict):
    best=None
    for i,data in enumerate(blocks):
        hi=1. if best is None else best['fraction']
        if hi==0:
            break
        caps=l.rank_windows(*data,3,strict,slots,hi,basis=cs.CARD,max_per=10)
        if not caps or caps[0][0]<-TOL:
            continue
        win=solve_cut(data,slots,strict,hi)
        if win is not None and (best is None or win['fraction']<hi):
            best=dict(win,observation=i+1)
    if best and best['fraction']>1e-4:
        below=best['fraction']-1.e-4
        # A separate one-basis-point check over every observation in the group.
        for data in blocks:
            caps=l.rank_windows(*data,3,strict,slots,below,basis=cs.CARD,max_per=10)
            if not caps or caps[0][0]<-TOL:
                continue
            trial=pick(data,slots,below,strict)
            if trial and trial['score']>=0:
                raise ArithmeticError('threshold check failed')
        best['tested_below']=below
    return best


def marginal(data,known):
    """Optimistically waive fixed fees, also bound disjoint throughput."""
    a,e,b=data
    z=pick(data,rate=costbatch.SHARED)
    if z is None:
        return None
    n=len(a)//10
    total=n*max(0.,z['score']+2e-5)
    limited=pick(data,limit=6,rate=costbatch.SHARED)
    result=dict(stock=len(a),even_if_every_basket_as_good=total,max_baskets=n,
                fixed=cs.CARD.fixed+cs.CARD.site,marginal=z['score'],
                old_cap=limited['score'] if limited else None,
                mix=z['mix'],inputs=z['inputs'],ask=z['ask'],ranks=z['net'],peak=z['peak'],
                gross3=sum(w*q[2] for w,q in z['depth'].values()),mean=z['mean'],
                exits=len(z['depth']),verified_thirds=sum(len(known.get(k,[]))>=3 for k in z['depth']))
    if z['score']>0:
        result['legs']=z['depth']
        result['remove']={}
        for g in z['mix']:
            other=pick(([r for r in a if r.group!=g],{k:v for k,v in e.items() if k!=g},b),rate=costbatch.SHARED)
            result['remove'][g]=None if other is None else other['score']
        result['wallet']=pick(data,rate=cs.WALLET)['score']
        alternative=pick(([r for r in a if r.key[0]!=max(z['inputs'],key=z['inputs'].get)],e,b),
                                         rate=costbatch.SHARED)
        result['without_main_skin']=alternative['score'] if alternative else None
    return result


def replay(folder,paths):
    by=defaultdict(list)
    for kind,data,known in panels(folder,paths):
        by[kind].append((data,known))
    results={}
    for kind,group in by.items():
        samples=[data for data,_ in group]
        baseline=[pick(data) for data in samples]
        if not all(baseline):
            raise ArithmeticError('missing depth; separate incomplete panel')
        best=max(baseline,key=lambda z:z['score'])
        results[kind]=dict(count=len(group),best=best, third_by_panel=[z['score'] for z in baseline],
           variable=[marginal(data,known) for data,known in group])
        for slots,strict,label in [(1,False,'one'),(2,False,'two'),(2,True,'safety')]:
            results[kind][label]=best_cut(samples,slots,strict)
        print(kind,best['score'],[(key,(v and v['fraction'])) for key in ('one','two','safety')
                                for v in [results[kind][key]]],flush=True)
    return results


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('reports',nargs='+',type=Path)
    args=p.parse_args()
    if args.out.suffix!='.json' or args.out.resolve() in {a.resolve() for a in args.reports}:
        p.error('separate output required')
    result=replay(args.folder,args.reports)
    reviewloop.write_json(args.out,result)
