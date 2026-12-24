"""Archived order books only. A discount is a controlled input, never new supply."""
import argparse
import json
import math
from pathlib import Path
from zipfile import ZipFile

import costaudit as audit
import reviewloop as loop

cs = loop.cs
l = cs.l


def check_result(x, bids, count, fraction, strict):
    if x is None:
        return
    legs = x['depth']
    if (sum(x['mix'].values()) != 10 or max(x['mix'].values()) > 6
            or set(x['mix']) & {'Arabesque','Prisma 2'}
            or abs(sum(p for p,q in legs.values())-1)>1e-8
            or len(x['discounted']) != count):
        raise ArithmeticError('invalid depth basket')
    pay = x['ask'] - fraction*sum(price for _,price in x['discounted'])
    if pay < 0:
        raise ArithmeticError('invalid discount')
    for j in range(3):
        gross = math.fsum(p*bids[k][j] for k,(p,_) in legs.items())
        if abs(x['net'][j]-audit.ledger(pay,gross)['card_reference']) > loop.TOL:
            raise ArithmeticError('mismatch in rank cash flow')
    if strict and (x['peak']>.45+1e-8 or x['floor']<12.):
        raise ArithmeticError('risk check failed')


def evaluate(items,exits,bids,count=0,fraction=0.,strict=False,reference=False):
    """Do not search at all if even the optimistic cap fails. Reference mode
    independently solves skipped cases as a guard against over-pruning."""
    if count not in (0,1,2) or not 0<=fraction<=1 or not items:
        raise ValueError('invalid price probe')
    if any(any(not 0<v<math.inf for v in q) or sorted(q,reverse=True)!=q for q in bids.values()):
        raise ValueError('invalid bid ladder')
    if len({x.key for x in items}) != len(items):
        raise ValueError('duplicate stock')
    ex = {g:v for g,v in exits.items() if g not in ('Arabesque','Prisma 2')}
    bands = l.rank_windows(items,ex,bids,3,strict,count,fraction,basis=cs.CARD)
    if not bands:
        return dict(action='no_covered_band',cap=None,checked=False,score=None)
    cap = bands[0][0]
    if not math.isfinite(cap):
        raise ArithmeticError('invalid ceiling')
    skip = cap < -loop.TOL
    if skip and not reference:
        return dict(action='stop_by_bound',cap=cap,checked=False,score=None)
    x = l.solve(items,ex,bids,3,strict,count,fraction,detail=True,basis=cs.CARD)
    check_result(x,bids,count,fraction,strict)
    score = None if x is None else x['score']
    if score is not None and (not math.isfinite(score) or score > cap+loop.TOL):
        raise ArithmeticError('unsafe skip')
    if skip:
        action = 'stop_by_bound'
    elif x is None:
        action = 'no_feasible_selection'
    elif abs(score)<=loop.TOL:
        action = 'review_boundary'
    elif score<=0:
        action = 'stop_after_solve'
    elif count and fraction:
        action = 'simulated_only'
    else:
        action = loop.gate(x['net'][:3], limits=strict)
    return dict(action=action,cap=cap,score=score,checked=True)


def replay(folder,reports,reference=False):
    with ZipFile(folder/'PYCSON_313_replay.zip') as z:
        schema=json.loads(z.read('PYCSON_313_replay/app/schema.json'))
    seen=set()
    out=[]
    for path in sorted(reports,key=lambda p:p.name):
        d=json.loads(path.read_text(encoding='utf-8-sig'))
        for sample in d.get('samples') or [d.get('sample',d)]:
            kind=sample['format']
            uid=(kind,sample.get('utc',''))
            if uid in seen:
                raise ValueError('duplicate observation')
            seen.add(uid)
            if kind=='PYCSON314.1':
                rows,ex,b,_=audit.unpack314(d,schema)
            else:
                rows,ex,b,_=l.unpack(sample,schema)
            row=dict(series=kind)
            for key,count,cut,strict in [('base',0,0.,False),('one20',1,.20,False),
                                         ('two20',2,.20,False),('target20',2,.20,True)]:
                row[key]=evaluate(rows,ex,b,count,cut,strict,reference)
            out.append(row)
    if not out:
        raise ValueError('no observations')
    return out


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('folder',type=Path)
    ap.add_argument('out',type=Path)
    ap.add_argument('reports',nargs='+',type=Path)
    ap.add_argument('--reference',action='store_true')
    args=ap.parse_args()
    loop.write_json(args.out,replay(args.folder,args.reports,args.reference))
