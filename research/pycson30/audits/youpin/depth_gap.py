"""Offline necessary changes in bid ranks. No buyer identification or order generation."""
from collections import Counter
from fractions import Fraction as F
from itertools import combinations, product
from math import ceil, floor
import json
from pathlib import Path
import sys

from display_pool import LOW, HIGH, material_sets, price_lists
from visible_bound import check, cost, out, timing


def baskets(d):
    """Keep first eight. All rows must already be eligible and re-seen, per input contract."""
    pinned, _ = material_sets(d)
    fixed, extras = [], []
    for i, book in enumerate(d['materials']):
        freq = Counter(w for w, _ in book)
        rows = sorted((w, p, i) for w, p in book if freq[w] == 1)
        n = (2, 6)[i]
        fixed.extend(rows[:n])
        extras.extend(rows[n:])
    check(len(fixed) == 8 and sum(x[1] for x in fixed) == pinned)
    if 'pins' in d:
        pool = sum(d['materials'], [])
        check(len(d['pins']) == 8 and all(type(k) is int and 0 <= k < len(pool) for k in d['pins']))
        check([(pool[k][0], pool[k][1], int(k >= len(d['materials'][0])))
               for k in d['pins']] == fixed)
    groups = {}
    for pair in combinations(extras, 2):
        ten = fixed + list(pair)
        lo, hi = [F(sum((w+s)*(5, 2)[i] for w, _, i in ten), 200000) for s in (-1, 1)]
        if LOW <= lo and hi < HIGH:
            g = sum(i for _, _, i in ten)
            groups.setdefault(g, []).append(sum(p for _, p, _ in ten))
    return pinned, groups


def upper(books, weights, shifts, rate, spend):
    # Each new or improved row displaces at most one old row at each rank.
    # None denotes no finite upper limit, never a quoted or guaranteed price.
    def margin(r):
        if max(shifts) >= r:
            return None
        return F(sum(w*b[r-k-1] for b, w, k in zip(books, weights, shifts)), 2000)/rate-spend
    return [margin(r) for r in (3, 4, 5)]


def possible(v, stage):
    if stage:
        return v[1] is None or v[1] >= -1
    return ((v[0] is None or v[0] >= 1) and (v[1] is None or v[1] > 0)
            and (v[2] is None or v[2] >= 0))


def solo(books, weights, rate, spend, j):
    # Other products stay at their (optimistic) anonymous ranks.
    result = []
    for r, target in ((4, -1), (3, 1), (4, 0), (5, 0)):
        other = sum(w*b[r-1] for i, (b, w) in enumerate(zip(books, weights)) if i != j)
        x = ((spend+target)*rate*2000-other)/weights[j]
        threshold = max(1, floor(x)+1 if r == 4 and target == 0 else ceil(x))
        result.append(dict(rank=r, required_fen=threshold,
                           missing=max(0, r-sum(p >= threshold for p in books[j]))))
    return dict(stage=result[0], strict=result[1:])


def support(books, weights, rate, spend, shifts):
    """Necessary old rows if the stage is not already unbounded at rank four."""
    if max(shifts) >= 4:
        return None
    ranks = [4-k for k in shifts]
    old = [b[r-1] for b, r in zip(books, ranks)]
    slack = sum(w*p for w, p in zip(weights, old)) - (spend-1)*rate*2000
    check(slack >= 0)
    needs = []
    for b, r, p, w in zip(books, ranks, old, weights):
        minimum = max(1, ceil(p-slack/w))
        qualified = sum(price >= minimum for price in b)
        needs.append(dict(required_originals=r, minimum_fen=minimum,
                          shown_at_or_above=qualified, spare=qualified-r))
    return dict(shifts=shifts, slack_cny=out(slack/2000), necessary=needs)


def bounds(books, g, cents, rate):
    w = [g, g, 10-g, 10-g]
    spend = cost(cents)
    def margins(b):
        return list(map(out, upper(b, w, [0]*4, rate, spend)))
    best = [[b[0]]*5 for b in books]
    result = dict(gallery=g, cents=cents, purchase_usd=out(spend),
                  display234=margins(books), all_at_top234=margins(best),
                  only_famas_at_top234=margins(books[:3]+best[3:]),
                  solo=[solo(books, w, rate, spend, j) for j in range(4)])
    for label, stage, s in [('stage', True, spend), ('strict', False, spend),
                            ('stress', False, spend*F('1.01'))]:
        limit = 4 if stage else 5
        for n in range(limit+1):
            passing = [k for k in product(range(n+1), repeat=4) if sum(k) == n
                       and possible(upper(books, w, k, rate, s), stage)]
            if passing:
                result[label] = dict(min_changes=n, allocations=passing)
                if stage:
                    result[label]['support'] = [support(books, w, rate, s, k) for k in passing]
                break
    return result


def audit(d):
    clock = timing(d)
    check(clock['strict_ms'] and clock['span_ms'] <= 30000)
    books, _ = price_lists(d)
    check(min(map(len, books)) >= 5)
    rate = F(d['cny_per_usd'])
    check(rate > 0)
    pinned, groups = baskets(d)
    # At most ONE unchanged row per price/quantity class could be unique,
    # even if another member of the class changes or disappears.
    classes = [[p for q, p in dict.fromkeys(map(tuple, rows))] for rows in d['books'][0]]
    def distinct_min(g, cents):
        if min(map(len, classes)) < 5:
            return None
        r = bounds(classes, g, cents, rate)
        return {mode: r[mode]['min_changes'] for mode in ('stage', 'strict', 'stress')}
    # At fixed g all three ranks have the same weights. Lower spend dominates.
    return dict(scope='anonymous_necessary_only_zero_exit_fees', timing=clock,
                pinned_cents=pinned, protected_pairs=sum(map(len, groups.values())),
                class_counts=list(map(len, classes)),
                groups=[dict(pairs=len(p), unique_class_lower=distinct_min(g, min(p)),
                             **bounds(books, g, min(p), rate))
                        for g, p in sorted(groups.items())],
                verified_buyers=0, eligible_windows=0, locked=False, net_ev=None)


if __name__ == '__main__':
    print(json.dumps(audit(json.loads(Path(sys.argv[1]).read_text(encoding='utf8'))), indent=2))
