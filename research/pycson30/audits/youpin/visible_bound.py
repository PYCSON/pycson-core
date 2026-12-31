"""Conditional exclusion only. Offline, no names, no buyer inference or locking."""
from collections import Counter
from fractions import Fraction as F
from itertools import combinations, pairwise
from pathlib import Path
import json
import sys


def check(value):
    if not value:
        raise ValueError('inconsistent display evidence')


def amount(n):
    return type(n) is int and n > 0


def out(v):
    return round(float(v), 7)


def cost(cents):
    check(cents >= 500)
    return (F(cents, 100) * F('1.039') + F('.35')) * (1 + F('.05') * 14 / 365)


def ladder(rows):
    check(len(rows) >= 5)
    for qty, fen, auto in rows:
        check(amount(qty) and qty <= 999 and amount(fen) and type(auto) is int and auto in (0, 1))
    # Each visible order contributes at most one buyer regardless of its quantity.
    prices = [r[1] for r in rows]
    check(prices == sorted(prices, reverse=True))
    return prices[2:5]


def timing(d):
    a, m, e = d['material_ms']
    b, c = d['book_ms']
    phases = [a, b, m, c, e]
    check(list(map(len, phases)) == [2, 4, 2, 4, 2])
    for phase in phases:
        for s, t in phase:
            check(type(s) is type(t) is int and 0 <= s < t)
    gaps = [min(s for s, _ in y) - max(t for _, t in x) for x, y in pairwise(phases)]
    check(min(gaps) >= 0)
    return dict(gaps_ms=gaps, strict_ms=min(gaps) > 0,
                span_ms=max(t for _, t in e) - min(s for s, _ in a))


def audit(d):
    times = timing(d)
    check(d['templates'] == [109917, 109937, 50146, 2137])
    check(d['exact_pin_matches'] == [[1]*8]*3)
    books, repeat = d['visible_books']
    check(len(books) == 4 and books == repeat)
    bids = [ladder(book) for book in books]
    rate = F(d['cny_per_usd'])
    check(rate > 0)
    aug, ump = d['materials']
    check(d['distinct_listing_counts'] == [len(aug)+len(ump)]*3)
    pins, extras = [], []
    for family, rows, size, low, high in ((0, aug, 2, 1500, 3800), (1, ump, 6, 3800, 4500)):
        counts = Counter(w for w, _ in rows)
        for w, p in rows:
            check(amount(w) and low <= w < high and amount(p))
        pick = sorted((w, p) for w, p in rows if counts[w] == 1)[:size]
        check(len(pick) == size)
        pins.extend(p for w, p in pick)
        # Relax duplicate float buckets for the two extra slots only.
        extras.extend((family, p) for w, p in rows if (w, p) not in pick)
    groups = {}
    for (i, a), (j, b) in combinations(extras, 2):
        groups.setdefault(6+i+j, []).append(a+b)
    check(groups)
    summary = []
    for gallery, pairs in sorted(groups.items()):
        spend = cost(sum(pins)+min(pairs))
        weights = [gallery]*2 + [10-gallery]*2
        gross = [F(sum(w*p for w, p in zip(weights, col)), 2000) for col in zip(*bids)]
        ceilings = [p/rate - spend for p in gross]
        summary.append(dict(gallery=gallery, pair_count=len(pairs), cheapest_pair_cents=min(pairs),
                            gross234_cny=list(map(out, gross)), cost_usd=out(spend),
                            upper234_usd=list(map(out, ceilings)),
                            upper234_stressed_usd=[out(v-spend/100) for v in ceilings],
                            max_fx_for_stage=out(gross[1]/(spend-1)),
                            stage_excluded=ceilings[1] < -1,
                            strict_excluded=ceilings[0] < 1 or ceilings[1] <= 0 or ceilings[2] < 0))
    return dict(scope='visible_rows_only', timing=times, pinned_cents=sum(pins),
                row_counts=list(map(len,books)), displayed_units=[sum(q for q,_,_ in x) for x in books],
                ranks345_fen=bids, groups=summary, stage_excluded=all(g['stage_excluded'] for g in summary),
                verified_buyers=[0]*4, independent_windows_added=0, net_ev_usd=None, ten_locked=False)


if __name__ == '__main__':
    print(json.dumps(audit(json.loads(Path(sys.argv[1]).read_text(encoding='utf8'))), indent=2))
