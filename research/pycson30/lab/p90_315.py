"""Offline six-P90 price ceilings and chronological inventory checks, USD.
Only four W fillers are repriced from one report. Never carry unfilled offers
forward. No API keys, order submission, or network connection.
"""
from collections import Counter

from itertools import product
from datetime import datetime
from pathlib import Path
import json
import math
import argparse

import reverse315 as rv

C, app = rv.C, rv.app
B = rv.ROUTES['fowl']
G = 'Glove'
TERMS = tuple(B['allocation'])
P90 = next(n for n,(g,*_) in B['inputs'].items() if g==G)
EPS = 1e-8
DAY = 86400
ANNUAL = .05


def number(x):
    if type(x) not in (int,float) or not 0 < x <= 1e6:
        raise ValueError('positive number required')
    return x


def instant(value):
    t = datetime.fromisoformat(value)
    if t.tzinfo is None:
        raise ValueError('timezone required')
    return t.timestamp()


def frontier(rows, limit):
    """Minimize price AND wear at each cardinality. Valid only when the
    lower bound on wear is automatic. Each physical signature enters once."""
    table = [[(0., 0)]] + [[] for _ in range(limit)]
    for wear, mills in sorted(rows, key=lambda r:r[1]):
        for n in range(limit,0,-1):
            best = math.inf
            keep = []
            for w,p in sorted(table[n] + [(u+wear,v+mills) for u,v in table[n-1]]):
                if p < best:
                    keep.append((w,p))
                    best = p
            table[n] = keep
    return table


def group_rows(rows):
    eng = app.Engine('fowl',rows)
    return {g:[(r.norm/app.UNIT,r.price) for r in eng.opts['W',n]]
            for n,(g,*_) in B['inputs'].items()}


def policies(rows, book, extra=0.):
    """For P90 raw mean >= .20, six contribute >=1.60 and four FT
    fillers contribute >=.60 normalized. Total exceeds Glove's lower 2.15.
    Every active output band contains [0.215,0.299)."""
    grouped = group_rows(rows)
    tabs = [frontier(grouped[g],4) for g in TERMS[:-1]]
    ladder = app.ladder(B,book)
    out = []
    for counts in product(range(5),repeat=3):
        if sum(counts)!=4:
            continue
        mix = Counter(dict(zip(TERMS,(*counts,6))))
        leg = app.weight(B,mix)
        limits = app.target.limits({'outputs':{k:B['outputs'][k] for k in leg}})
        if (abs(limits[0]-.215)>EPS or abs(limits[1]-.299)>EPS):
            raise ArithmeticError('unexpected band')
        prices = app.gross(B,mix,ladder)
        if prices[2] is None or min(ladder[t][2] for t in leg)*.9506*.98<12:
            continue
        peak = max(leg[t]*ladder[t][2] for t in leg)/prices[2]
        if peak>.45:
            continue
        joints = product(*(tab[n] for n,tab in zip(counts,tabs)))
        pairs = sorted((sum(u for u,v in x),sum(v for u,v in x)) for x in joints)
        prev = math.inf
        for w,p in pairs:
            if p>=prev:
                continue
            prev = p
            # Six P90 inputs each normalized by .75 contribute 8 times their raw mean.
            end = (limits[1]*10-w)/8
            if end<=.20+EPS:
                break
            out.append(dict(counts=list(counts),end=end,ask=p/1000,
                            support_cost=C.cost([p/1000])+extra,
                            returns=[v*C.sell if v is not None else None for v in prices[1:4]]))
    return out


def evaluate(options, avg, rank=3, haircut=0.):
    if rank not in (2,3,4) or not .20<=avg<.38 or not 0<=haircut<1:
        raise ValueError('invalid projection')
    candidates = ((o['returns'][rank-2]*(1-haircut)-o['support_cost'],o)
                  for o in options if avg+EPS<o['end'] and o['returns'][rank-2] is not None)
    return max(candidates,key=lambda x:x[0],default=(None,None))


def inventory(receipts, when):
    """Six actual occupied slots, paid USD includes every buy-side charge.
    The latest verified availability controls the whole set. No future receipt.
    Extra carry applies before the usual acquisition-to-settlement period."""
    if len(receipts)!=6:
        raise ValueError('exactly six receipts')
    now = instant(when)
    items, dates, unlocks = {}, [], []
    for t in receipts:
        if t['name']!=P90:
            raise ValueError('wrong material')
        w = app.item(B,[P90,'W',t['wear'],1.]).raw
        start, end = instant(t['acquired']), instant(t['usable'])
        if w in items or start>now or end<start:
            raise ValueError('duplicate, future or invalid receipt')
        items[w] = number(t['paid_usd'])
        dates.append(start)
        unlocks.append(max(end,start+7*DAY))
    await_days = max(0.,(max(unlocks)-now)/DAY)
    # The last four fillers are new. Charge earlier purchases their full age too.
    carry = sum(p*(1+ANNUAL*(14+(now-t)/DAY)/365)
                for p,t in zip(items.values(),dates))
    return dict(mean=sum(items)/6, paid=sum(items.values()), carried=carry,
                locked_days=await_days, ready=not await_days)


def audit(sample, receipts=None):
    q = rv.validate(sample)
    if sample['code']!='fowl':
        raise ValueError('need a complete B observation')
    frames = policies(sample['rows'],q,sample['extra'])
    report = dict(evidence='price_limits_only', eligible_for_review=False,
                  options=frames, pending_filler_unlock=True)
    if receipts is not None:
        inv = inventory(receipts,sample['started'])
        report['held'] = inv
        if inv['ready'] and inv['mean']>=.20:
            val,plan = evaluate(frames, inv['mean'])
            if plan:
                report['conditional_net'] = [None if cash is None else
                    cash-plan['support_cost']-inv['carried'] for cash in plan['returns']]
                report['fill_counts'] = plan['counts']
    return report


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('observation',type=Path)
    parser.add_argument('--receipts',type=Path)
    args = parser.parse_args()
    read = lambda p: json.loads(p.read_text(encoding='utf-8-sig'))
    print(json.dumps(audit(read(args.observation),read(args.receipts) if args.receipts else None),
                     allow_nan=False,ensure_ascii=False))
