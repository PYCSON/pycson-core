"""IGXE displayed-price counterfactual. No account, depth or order inference."""
from collections import Counter
from fractions import Fraction as F
from itertools import combinations
import json
from math import ceil
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'youpin'))
from visible_bound import amount, check, cost, out, timing

PRODUCTS = (685761, 685864, 649907, 649866)


def pinned_pool(d):
    aug, ump = d['materials']
    n = len(aug) + len(ump)
    check(10 <= n <= 20)
    check(d['distinct_listing_counts'] == [n]*3 and all(map(amount, d['distinct_listing_counts'])))
    check(d['exact_matches'] == [[1]*n]*2 and all(amount(v) for row in d['exact_matches'] for v in row))
    pool, pins = [], []
    for g, rows, size, lo, hi in ((0, aug, 2, 1500, 3800), (1, ump, 6, 3800, 4500)):
        freq = Counter(w for w, _ in rows)
        start = len(pool)
        for w, p in rows:
            check(amount(w) and lo <= w < hi and amount(p))
            pool.append((g, p))
        unique = sorted((w, start+i) for i, (w, _) in enumerate(rows) if freq[w] == 1)
        check(len(unique) >= size)
        pins.extend(i for _, i in unique[:size])
    check(d['pins'] == pins and all(type(i) is int for i in d['pins']))
    return pool, set(pins)


def cash_example(fen, step):
    # Illustration only. One withdrawal per sale, trade charge rounded up to fen.
    balance = fen - ceil(F(6*fen, 1000))
    if not 200 < balance <= 1000000:
        return None
    return balance - max(200, step*ceil(F(8*balance, 1000*step)))


def scenarios(pool, pins, paid):
    # Free slot has either family and unrestricted wear. No claimed listing.
    cheapest = {}
    for idx in combinations(range(len(pool)), paid):
        if not pins.issubset(idx):
            continue
        g, cents = map(sum, zip(*(pool[i] for i in idx)))
        for total in range(g, g+11-paid):
            if 0 < total < 10:
                cheapest[total] = min(cheapest.get(total, cents), cents)
    check(cheapest)
    return cheapest


def gross(prices, g):
    return F(sum(p*w for p, w in zip(prices, (g, g, 10-g, 10-g))), 2000)


def bound(choices, prices, fx):
    values = [(gross(prices, g), cost(p), g, p) for g, p in sorted(choices.items())]
    def best(k):
        return max((q/fx-k*c, g) for q, c, g, _ in values)
    upper, winner = best(1)
    stress, _ = best(F('1.01'))
    check(min(c for _, c, _, _ in values) > 1)
    return dict(min_cents_by_gallery=choices, best_g=winner,
                upper_usd=out(upper), upper_stress_usd=out(stress),
                stage_excluded=upper < -1, strict_excluded=upper < 1,
                fx_stage_max=out(max(q/(c-1) for q, c, _, _ in values)),
                stage_shortfall_cny=out(max(0, -1-upper)*fx))


def audit(d):
    ts = timing(d)
    check(ts['span_ms'] <= 30000)
    a, b = d['cards']
    check(len(a) == 4 and a == b)
    for read in (a, b):
        for expected, (pid, price, count) in zip(PRODUCTS, read):
            check(amount(pid) and pid == expected and amount(price) and amount(count))
    fx = F(d['cny_per_usd'])
    check(fx > 0)
    pool, pins = pinned_pool(d)
    prices = [p for _, p, _ in a]
    nine = scenarios(pool, pins, 9)
    ten = scenarios(pool, pins, 10)
    pin_cents = sum(pool[i][1] for i in pins)
    # Favor the seller by flooring the fee to a fen, ignore withdrawal.
    after_sale = [p - 6*p//1000 for p in prices]
    one_cent = {g: cents+1 for g, cents in nine.items()}
    # Invert the affine procurement cost at the stage threshold.
    budgets = {g: out(5*(gross(prices, g)/fx+1-cost(pin_cents)) /
                      (cost(pin_cents+500)-cost(pin_cents))) for g in ten}
    return dict(scope='conditional_on_display_prices_as_caps_only', timing=ts,
                displayed_counts=[q for _, _, q in a], pinned_cents=pin_cents,
                fixed8_pair_stage_budget_usd=budgets,
                fixed8_plus2=bound(ten, prices, fx),
                fixed8_plus1_plus_free=bound(nine, prices, fx),
                fixed8_plus1_plus_cent=bound(one_cent, prices, fx),
                fixed8_plus1_plus_free_sale_fee=bound(nine, after_sale, fx),
                any10=bound(scenarios(pool, set(), 10), prices, fx),
                any9_plus_free=bound(scenarios(pool, set(), 9), prices, fx),
                illustrative_cash_fen={str(step): [cash_example(p, step) for p in prices]
                                       for step in (1, 100)},
                verified_buyers=[0]*4, eligible_windows_added=0, net_ev_usd=None, locked=False)


if __name__ == '__main__':
    print(json.dumps(audit(json.loads(Path(sys.argv[1]).read_text(encoding='utf8'))), indent=2))
