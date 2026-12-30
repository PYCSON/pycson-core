"""Read-only necessary conditions for replacing missing scans with repeat quotes.

No inference from silence. No bid or identity evidence. The optimistic bounds
are conditional on using explicit quotes on both sides in a single 30s span.
"""
from bisect import bisect_right
from collections import Counter
from fractions import Fraction as F
from itertools import combinations
from math import comb
from typing import NamedTuple
import json
import sys
import zipfile

import bands
import join
import ready
from verify import CARRY, FX, alias, check, number, uniq

SPAN = 30000
LOW, HIGH = (10*x for x in bands.bounds(join.PR))


class Quote(NamedTuple):
    t: int
    bucket: tuple
    key: str
    price: int
    family: int
    wear: F


def brackets(health):
    """Same-session positive traffic. Endpoints themselves do not certify a row."""
    times = []
    for _, _, t, kind, _, value in sorted(health, key=lambda r: (r[2], r[0])):
        traffic = kind == 'traffic'
        if kind in join.BAD or traffic and (not number(value) or times and t-times[-1] > 8000):
            if len(times) > 1:
                yield times[0], times[-1]
            times = []
        if traffic and number(value):
            times.append(t)
    if len(times) > 1:
        yield times[0], times[-1]


def load(path):
    with zipfile.ZipFile(path) as z:
        check(len(set(z.namelist())) == len(z.namelist()) == 5)
        check(sum(i.file_size for i in z.infolist()) < 2**32)
        meta = json.loads(z.read('manifest.json'), object_pairs_hook=uniq)
        sm = meta['summary']
        check(sm['format'] == 'PYCSON-316-summary-v1' and sm['source'] == 'Waxpeer'
              and sm['unit'] == 'USD/1000' and z.getinfo('scans.jsonl').file_size == 0)
        check(meta['columns']['events'] == 'seq sid ms n item kind mills wear delivery paint change_mills')
        sessions = list(map(json.loads, z.open('sessions.jsonl')))
        check(len(sessions) == 1)
        sid = sessions[0][0]
        names = {int(k): s for k,s in meta['names'].items() if s in join.SPECS}
        check(bool(names))
        health = list(map(json.loads, z.open('health.jsonl')))
        check(all(r[1] == sid and sm['from_ms'] <= r[2] <= sm['until_ms'] for r in health))
        ranges = list(brackets(health))
        starts = [a for a,b in ranges]
        groups = [[] for _ in ranges]
        counts = Counter()
        with z.open('events.jsonl') as src:
            for _, s, t, n, key, kind, p, w, delivery, paint, _ in map(json.loads, src):
                check(s == sid and sm['from_ms'] <= t <= sm['until_ms'])
                counts[kind] += 1
                if n not in names or kind not in ('new','update'):
                    continue
                check(alias(key) and number(p) and type(w) in (float,int))
                attr = join.shape([n,key,p,w,paint,None,delivery], names)
                j = bisect_right(starts,t)-1
                if attr and j >= 0 and starts[j] < t < ranges[j][1]:
                    groups[j].append(Quote(t,attr[2:],key,p,attr[0],attr[1]))
        check(counts == sm['last_24h']['events'])
        return groups


def put(book, q):
    if q.bucket not in book or q.price < book[q.bucket].price:
        book[q.bucket] = q


def inspect(groups, gap, span=SPAN, limit=3000000):
    """Exhaust distinct left edges and cuts. Refuse a partial search."""
    check(0 < gap <= span)
    peak = 0
    floor = {}
    intervals = []
    mixes = set()
    def lower(k,v):
        if k not in floor or v < floor[k]:
            floor[k] = v
    for group in groups:
        rows = sorted(group,key=lambda r:r.t)
        attr = {}
        for r in rows:
            check(attr.setdefault(r.bucket,(r.family,r.wear)) == (r.family,r.wear))
        times = [r.t for r in rows]
        for i, start in enumerate(times):
            if i and start == times[i-1]:
                continue
            block = rows[i:bisect_right(times,start+span)]
            if len(block) < 16:
                continue
            # Require at least eight buckets with a non-higher later quote.
            # This cheap necessary test does not yet demand one common cut.
            future = {}
            possible = set()
            for q in reversed(block):
                k = q.bucket,q.key
                if k in future and future[k] <= q.price:
                    possible.add(q.bucket)
                future[k] = min(q.price, future.get(k,q.price))
            if len(possible) < 8:
                continue
            any_time = {}
            for q in block:
                put(any_time,q)
            for cut in sorted({q.t for q in block if q.t+gap <= start+span}):
                future = {}
                pre = {}
                base = {}
                for q in reversed(block):
                    k = q.bucket,q.key
                    if q.t >= cut+gap:
                        future[k] = min(q.price, future.get(k,q.price))
                    if q.t <= cut:
                        put(pre,q)
                        if k in future and future[k] <= q.price:
                            put(base,q)
                if len(base) < 8:
                    continue
                intervals.append((start,start+span))
                peak = max(peak,len(base))
                limit -= comb(len(base),8)*(1 + comb(len(any_time)-8,2))
                if limit < 0:
                    raise ValueError('enumeration limit; no bound')
                for eight in combinations(base.values(),8):
                    cost = sum(q.price for q in eight)
                    wear = sum(q.wear for q in eight)
                    lower('eight',cost)
                    if wear >= HIGH or wear+2 < LOW:
                        lower('excluded_eight_min_sum',wear)
                        continue
                    lower('eight_possible_wear',cost)
                    reserved = {q.bucket for q in eight}
                    g = sum(q.family == 0 for q in eight)
                    for x,y in combinations(any_time.keys()-reserved,2):
                        a,b = any_time[x],any_time[y]
                        if not LOW <= wear+a.wear+b.wear < HIGH:
                            continue
                        gallery = g + (a.family == 0) + (b.family == 0)
                        if not 1 <= gallery <= 9:
                            continue
                        mixes.add(gallery)
                        lower('ten_any_time',cost+a.price+b.price)
                        lower('any_gallery_'+str(gallery),cost+a.price+b.price)
                        if x in pre and y in pre:
                            lower('ten_before',cost+pre[x].price+pre[y].price)
                            lower('before_gallery_'+str(gallery),cost+pre[x].price+pre[y].price)
    # Union of overlapping search envelopes, not a number of independent samples.
    merged = []
    for a,b in sorted(intervals):
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(b,merged[-1][1])
        else:
            merged.append([a,b])
    excluded = floor.pop('excluded_eight_min_sum',None)
    return dict(gap_ms=gap,span_ms=span,peak_if_eight=peak,overlap_clusters=len(merged),
                gallery_counts_any_time=sorted(mixes),lower_mills=floor,
                min_excluded_wear_sum=str(excluded) if excluded is not None else None)


def necessary(mills, stress=False):
    # Replace both fee ceilings by their fractional values. This overstates
    # each payout. A weighted mean with g/20 and (10-g)/20 lies on a 1/20
    # fen grid. Reject only below these grid points; passing proves nothing.
    cost = (F(mills,1000)*F('1.039')+F('.35'))*CARRY
    if stress:
        cost *= F('1.01')
    def threshold(margin, strict):
        raw = (cost+margin+F('.99'))*FX*2000 / (F('.985')*F('.99')**3)
        return raw//1+1 if strict else -(-raw//1)
    return [threshold(1,False),threshold(0,True),threshold(0,False)]


def scenario(groups, gap):
    out = inspect(groups,gap)
    out['minimum_weighted_yuan_times_2000'] = {
        k: dict(normal=necessary(v), stress=necessary(v,True))
        for k,v in out['lower_mills'].items() if '_gallery_' in k}
    return out


def report(groups):
    return dict(scope='single session, empty scans, optimistic tape only',
                bracketed_quotes=sum(map(len,groups)),positive_segments=len(groups),
                wear_sum_ge=str(LOW),wear_sum_lt=str(HIGH),
                one_pass=scenario(groups,ready.PASS_MIN),two_pass=scenario(groups,ready.B_MIN),
                verified_windows=0,net_ev_usd=None)


if __name__ == '__main__':
    print(json.dumps(report(load(sys.argv[1])),indent=2,sort_keys=True))
