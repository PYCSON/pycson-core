"""Upper limits on the value of resolving identities within one displayed pool."""
from collections import Counter
from fractions import Fraction as F
from itertools import combinations
import json
from pathlib import Path
import sys

from visible_bound import amount, check, cost, out, timing

# Panel/audit.js in millionths. Common protected FT band on normalized mean.
MAP = ((0, 730496), (0, 597321), (10000, 690000), (0, 500000))
LOW = max(F(150500-a, b) for a, b in MAP)
HIGH = min(F(379500-a, b) for a, b in MAP)


def material_sets(d):
    aug, ump = d['materials']
    n = len(aug) + len(ump)
    check(10 <= n <= 20 and d['distinct_listing_counts'] == [n]*3)
    check(all(amount(k) for k in d['distinct_listing_counts']))
    check(d['exact_matches'] == [[1]*n]*2)
    check(all(amount(k) for row in d['exact_matches'] for k in row))
    pool, pins = [], set()
    for g, rows, count, lo, hi, scale in ((0, aug, 2, 1500, 3800, 5),
                                          (1, ump, 6, 3800, 4500, 2)):
        freq = Counter(w for w, _ in rows)
        for w, p in rows:
            check(amount(w) and lo <= w < hi and amount(p))
            # Outward enclosure. Unit 1/20000, expanding by one displayed tick.
            pool.append((g, p, (w-1)*scale, (w+1)*scale))
        start = len(pool)-len(rows)
        eligible = sorted((w, start+i) for i, (w, _) in enumerate(rows) if freq[w] == 1)
        check(len(eligible) >= count)
        pins.update(i for _, i in eligible[:count])
    totals = {'fixed8': {}, 'any10': {}}
    for indices in combinations(range(n), 10):
        g, price, low, high = map(sum, zip(*(pool[i] for i in indices)))
        if not 0 < g < 10:
            continue
        possible = low < HIGH*200000 and high >= LOW*200000
        for key in ('any10', 'fixed8'):
            if key == 'fixed8' and not pins.issubset(indices):
                continue
            group = totals[key].setdefault(g, dict(count=0, possible_ft=0, min_cents=price))
            group['count'] += 1
            group['possible_ft'] += int(possible)
            # Keep even impossible wear for the upper bound. Never narrow by rounding.
            group['min_cents'] = min(price, group['min_cents'])
    check(all(totals.values()))
    return sum(pool[i][1] for i in pins), totals


def price_lists(d):
    check(d['templates'] == [109917, 109937, 50146, 2137])
    first, repeat = d['books']
    check(len(first) == 4 and first == repeat)
    raw, single = [], []
    check(all(amount(q) and amount(p) for books in (first, repeat)
              for book in books for q, p in book))
    for book in first:
        prices = [p for q, p in book]
        check(prices == sorted(prices, reverse=True))
        freq = Counter(map(tuple, book))
        raw.append(prices)
        single.append([p for q, p in book if freq[q, p] == 1])
    return raw, single


def limits(groups, books, rate):
    check(rate > 0)
    if min(map(len, books)) < 5:
        return dict(depth_impossible=True)
    lines = []
    for g, stats in sorted(groups.items()):
        spend = cost(stats['min_cents'])
        gross = [F(sum(w*book[k] for w, book in zip((g, g, 10-g, 10-g), books)), 2000)
                 for k in (2, 3, 4)]
        upper = [p/rate-spend for p in gross]
        def threshold(s):
            return min(gross[0]/(s+1), gross[1]/s, gross[2]/s)
        lines.append(dict(g=g, cost_usd=out(spend), gross234_cny=list(map(out, gross)),
                          upper234_usd=list(map(out, upper)),
                          stressed234_usd=[out(v-spend/100) for v in upper],
                          stage_fx=out(gross[1]/(spend-1)), strict_fx=out(threshold(spend)),
                          stress_fx=out(threshold(spend*F('1.01'))),
                          stage_excluded=upper[1] < -1,
                          strict_excluded=upper[0] < 1 or upper[1] <= 0 or upper[2] < 0))
    return dict(depth_impossible=False, by_gallery_count=lines,
                best_stage_upper_usd=max(r['upper234_usd'][1] for r in lines),
                stage_fx_ceiling=max(r['stage_fx'] for r in lines),
                strict_fx_ceiling=max(r['strict_fx'] for r in lines),
                stress_fx_ceiling=max(r['stress_fx'] for r in lines),
                stage_excluded=all(r['stage_excluded'] for r in lines),
                strict_excluded=all(r['strict_excluded'] for r in lines))


def audit(d):
    clock = timing(d)
    check(clock['strict_ms'] and clock['span_ms'] <= 30000)
    pinned, pools = material_sets(d)
    raw, unique = price_lists(d)
    rate = F(d['cny_per_usd'])
    scenarios = {}
    for label, books in [('all_rows', raw), ('unique_qty_price_only', unique)]:
        scenarios[label] = dict(rows=list(map(len, books)),
                                **{key: limits(groups, books, rate) for key, groups in pools.items()})
    return dict(scope='display_only_no_buyer_inference', timing=clock, pinned_cents=pinned,
                cny_per_usd=d['cny_per_usd'], pools=pools, scenarios=scenarios,
                confirmed_buyers=[0]*4, eligible_windows_added=0, net_ev_usd=None, locked=False)


if __name__ == '__main__':
    print(json.dumps(audit(json.loads(Path(sys.argv[1]).read_text(encoding='utf8'))), indent=2))
