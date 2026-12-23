"""Optimistic all-FT cost and payout bounds. No trades, no credentials.

Each quote is (collection, item fingerprint, venue, USD, normalized wear).
The book maps F0/F1/... to USD quote ceilings by rank. Preserve missing
ladders as unknown. A nonnegative bound does not construct a basket.
"""
from collections import defaultdict
from itertools import product
from math import isfinite
from heapq import nsmallest

BUY=1.0722223808219178
SITE=.35067123287671226
SELL=.9084380382
SERIES='FMZAKH'
BASE=(0.,.0625,.125,.25,.5,1.,1.5,2.,3.,4.,5.,7.,10.,15.,25.,50.)
EPS=1.e-7


def capped(parts):
    """Max sum under component ceilings and 45% share. Two can bind."""
    x=sorted(parts,reverse=True)
    return min(sum(x),sum(x[1:])/.55,sum(x[2:])/.10)


def patterns(series):
    for ns in product(range(7),repeat=len(series)):
        if sum(ns)==10:
            yield tuple((s,n) for s,n in zip(series,ns) if n)


def lower_tables(quotes, prices):
    # Any legal ten have sum(w) <= 3.795. For nonnegative t their cost is
    # >= sum of the n cheapest (price*BUY + t*wear) per series minus 3.795*t.
    groups=defaultdict(dict)
    for s,key,v,p,w in quotes:
        groups[s][key]=min(groups[s].get(key,(float('inf'),1)),(p,w))
    tables=[]
    for t in prices:
        table={}
        for s,g in groups.items():
            line=[0.]
            for x in nsmallest(6,(p*BUY+t*w for p,w in g.values())):
                line.append(line[-1]+x)
            table[s]=line
        tables.append((t,table))
    return tables


def lower(q, penalties, extra):
    # Only classify W-only, one other venue, or 2+ venues. More venues can
    # only add fees. Ignore low balance costs throughout to favor the basket.
    by=defaultdict(list)
    for row in q:
        by[row[2]].append(row)
    configs=[(1,rows) for rows in by.values()]
    if len(by)>1:
        configs.append((2,q))
    tests=[]
    for count,rows in configs:
        tables=lower_tables(rows,penalties)
        tests.append((.99+extra+count*SITE,tables))
    def estimate(pattern):
        value=float('inf')
        for fixed,tables in tests:
            if any(len(tables[0][1].get(s,()))<=n for s,n in pattern):
                continue
            value=min(value,fixed+max(sum(tab[s][n] for s,n in pattern)-3.795*t for t,tab in tables))
        return value
    return estimate


def bounds(quotes,book,extra=0,penalties=BASE):
    q=list(quotes)
    if not(isfinite(extra) and extra>=0 and penalties and all(0<=v<=1e4 for v in penalties)):
        raise ValueError('parameters')
    seen={}
    available=set()
    for s,key,v,p,w in q:
        if s not in tuple(SERIES) or not (0<p<=1e5 and 0<=w<=1 and v and key):
            raise ValueError('quote')
        if seen.setdefault(key,(s,w))!=(s,w):
            raise ValueError('conflicting fingerprint')
        available.add(s)
    series=[]
    for s in SERIES:
        if s not in available:
            continue
        for i in (0,1):
            vals=book.get(s+str(i),())
            if any(not(0<x<=1e6) for x in vals) or list(vals)!=sorted(vals,reverse=True):
                raise ValueError('ladder')
        if all(len(book.get(s+str(i),()))>=3 for i in (0,1)):
            series.append(s)
    floor=lower(q,penalties,extra)
    records=[]
    for pat in patterns(series):
        cost=floor(pat)
        if not isfinite(cost):
            continue
        factors=[(book[s+str(i)],n*SELL/20) for s,n in pat for i in (0,1)]
        second=sum(b[1]*z for b,z in factors)
        third=[b[2]*z for b,z in factors]
        payout=capped(third)
        # Favor the basket at numerical thresholds. Never infer pass from this bound.
        safe=all(b[2]*.9506*.98>=12-EPS for b,z in factors)
        margin=min(second-1,payout)-cost+EPS
        records.append(dict(mix=' '.join(s+str(n) for s,n in pat),cost_floor=cost-EPS,
                     third_max=sum(third)-cost+EPS, share_max=payout-cost+EPS,
                     margin=margin if safe else None))
    return dict(covered=series,missing=[s for s in SERIES if s in available and s not in series],
                records=records)


def best(result,metric='margin',exclude=''):
    return max((v for v in result['records'] if v[metric] is not None
                and not any(k in v['mix'] for k in exclude)),key=lambda v:v[metric],default=None)
