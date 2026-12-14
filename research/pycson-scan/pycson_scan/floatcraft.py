"""Float-crafting search (卡磨, v0.5): choose WHICH wears to buy so that every possible output lands in a better wear.

Idea. With every input at the WORST float of its wear band (what you get when you buy the cheapest listing of that
band), the average input float is a sum we control by mixing bands, e.g. 3 x FN + 7 x FT instead of 10 x MW. The
output float is  o.min + A * (o.max - o.min)  where A is the average input float, raw or range-normalised (the two
common models). Requiring BOTH the raw and the normalised average to be <= A (each input counts with
max(raw, normalised)) makes the result hold under either model. Since v0.5 the default is
float_model="normalized" only: CS2 normalises each input by its own float range since the 2025-10-23 update
(user-accepted 2026-11-27; sources: pirateswap, csdelta, csboard). float_model="both" keeps the old conservative rule. The contract value only changes where some output
crosses a wear boundary, so only those A ("breakpoints") are evaluated.

For every collection a DP gives the cheapest multiset of n inputs (any skin of that collection and tier, any wear
band, normal or Souvenir in normal mode) whose float sum is <= S. One- and two-collection contracts are combined
from these tables. Outputs use the realistic exit value (search.output_values_real) and the route hold haircut;
probability = min over the two models (collection share / pooled tickets).

Assumptions are conservative: an input is assumed to sit at the worst float of its band, so any cheapest listing
of that band works; better floats only improve the result. Requires numpy.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import Decimal
from itertools import combinations

import numpy as np

from .catalog import TIERS, WEAR_BANDS
from .search import haircut_for, hold_days, output_values, output_values_real, rep_float, route_groups, \
    _check_currency

STEP = 0.002                 # float-sum resolution
NB = int(round(10 / STEP))   # bins for a sum of 10 floats <= 10
BOUNDS = (0.07, 0.15, 0.38, 0.45)
WEAR_ORDER = ("FN", "MW", "FT", "WW", "BS")


def _wear(x: float) -> str:
    for c, _lo, hi in WEAR_BANDS:
        if x < hi:
            return c
    return "BS"


# "Picked float" options (v0.5): for cheap inputs the listing price hardly depends on the float INSIDE a wear band,
# so a buyer can pick a low-float copy of the band for about the floor price. Each band therefore also offers an
# option at quantile PICK_Q[band] of the band (inside the skin's own range) at floor x (1 + PICK_PREMIUM).
# FN is excluded by default: very low FN floats are rare and priced (confirmed by the user's BUFF check 2026-11-27).
PICK_Q = {"MW": 0.25, "FT": 0.15, "WW": 0.30, "BS": 0.10}
PICK_PREMIUM = 0.10


@dataclass(frozen=True)
class FOpt:
    skin: object
    wear: str
    souvenir: bool
    market: str
    price: Decimal
    cost: float
    feff: float
    fbin: int
    picked: float | None = None    # None = any copy of the band (worst float assumed); else max float to pick


def collection_options(catalog, book, buy_markets, stattrak, fees, souvenir=True, min_listings=30, pick=True,
                       pick_q=None, pick_premium=PICK_PREMIUM, float_model="normalized"):
    """(collection, tier) -> list[FOpt]: cheapest listing per (skin, wear) across buy markets, with enough supply."""
    pl = fees.get("platforms", {})
    mult = {m: (1 + Decimal(pl.get(m, {}).get("buyer_fee", "0"))) * Decimal(pl.get(m, {}).get("cash_per_price_unit", "1"))
            for m in buy_markets}
    out = {}
    for (col, tier), skins in catalog.by_collection_tier().items():
        opts = []
        for s in skins:
            if stattrak and not s.stattrak:
                continue
            rng = s.max_float - s.min_float
            for w in s.wears():
                f = rep_float(s, w)
                if f is None:
                    continue
                feff = (f - s.min_float) / rng if float_model == "normalized" else max(f, (f - s.min_float) / rng)
                variants = [(False, s.market_hash_name(w, stattrak))]
                if souvenir and not stattrak and s.souvenir:
                    variants.append((True, s.market_hash_name(w, souvenir=True)))
                best = None
                for sv, mhn in variants:
                    n = sum((book.sell_count(mhn, m) or 0) for m in buy_markets if book.ask(mhn, m) is not None)
                    if n < min_listings:
                        continue
                    for m in buy_markets:
                        p = book.ask(mhn, m)
                        if p is None:
                            continue
                        c = p * mult[m]
                        if best is None or c < best[0]:
                            best = (c, sv, m, p)
                if best:
                    opts.append(FOpt(s, w, best[1], best[2], best[3], float(best[0]), feff,
                                     int(math.ceil(feff / STEP - 1e-9))))
                    q = (pick_q or PICK_Q).get(w) if pick else None
                    if q is not None:
                        lo, hi = next((a, b) for c, a, b in WEAR_BANDS if c == w)
                        lo, hi = max(lo, s.min_float), min(hi, s.max_float)
                        fp = lo + q * (hi - lo)
                        if fp < f:
                            fe = (fp - s.min_float) / rng if float_model == "normalized" else max(fp, (fp - s.min_float) / rng)
                            opts.append(FOpt(s, w, best[1], best[2], best[3], float(best[0]) * (1 + pick_premium), fe,
                                             int(math.ceil(fe / STEP - 1e-9)), round(fp, 4)))
        if opts:
            out[(col, tier)] = opts
    return out


def dp_tables(opts):
    """best[n][b]: min cost of n inputs with float-bin sum exactly b; choice[n][b]: last option used.
    pref[n][b]: min cost with sum <= b; parg[n][b]: the exact b achieving it."""
    best = np.full((11, NB + 1), np.inf)
    choice = np.full((11, NB + 1), -1, dtype=np.int32)
    best[0, 0] = 0.0
    for n in range(1, 11):
        for j, o in enumerate(opts):
            if o.fbin > NB:
                continue
            cand = np.full(NB + 1, np.inf)
            cand[o.fbin:] = best[n - 1, :NB + 1 - o.fbin] + o.cost
            better = cand < best[n]
            best[n][better] = cand[better]
            choice[n][better] = j
    pref = np.minimum.accumulate(best, axis=1)
    idx = np.arange(NB + 1)
    hit = np.where(best == pref, idx[None, :], -1)
    parg = np.maximum.accumulate(hit, axis=1)
    return best, choice, pref, parg


def rebuild(opts, choice, n, b):
    items = []
    while n > 0:
        j = int(choice[n][b])
        items.append(opts[j])
        b -= opts[j].fbin
        n -= 1
    return items


def breakpoints(pool):
    """Average-float targets A just below each point where some output changes wear, plus A = 1 (no target)."""
    out = {1.0}
    for o in pool:
        r = o.max_float - o.min_float
        for t in BOUNDS:
            a = (t - o.min_float) / r - 1e-4
            if 0 < a < 1:
                out.add(round(a, 6))
    return sorted(out)


def ev_at(groups_k, pools, vals, A):
    """min over the two probability models of the expected (net) output value at average float A;
    None if a needed price is missing. groups_k: {collection: k}."""
    tickets = sum(k * len(pools[c]) for c, k in groups_k.items())
    share = pooled = 0.0
    for c, k in groups_k.items():
        n = len(pools[c])
        for o in pools[c]:
            v = vals.get(o.name, {}).get(_wear(o.min_float + A * (o.max_float - o.min_float)))
            if v is None:
                return None
            share += (k / 10) / n * v
            pooled += k / tickets * v
    return min(share, pooled)


def scan_floatcraft(catalog, book, buy_markets, sell_markets, fees, haircut=None, stattrak_modes=(False, True),
                    tiers=("Con", "Ind", "Mil", "Res", "Cla"), min_cost=50.0, max_cost=1000.0, min_profit=20.0,
                    min_roi=0.10, min_gain=0.10, min_input_listings=30, min_output_listings=3, pairs=True,
                    output_hold_days=None, top_n=300, pick=True, float_model="normalized", pick_q=None,
                    pick_premium=PICK_PREMIUM):
    """Returns (rows, stats). A row is kept when, at its best target A:
    min_cost <= cost <= max_cost, profit >= min_profit, ROI >= min_roi, and the float target adds at least
    min_gain x cost compared with the same collections bought at the cheapest bands without a target (A = 1)."""
    _check_currency(fees, list(buy_markets) + list(sell_markets))
    groups = route_groups(fees, buy_markets)
    idx = catalog.by_collection_tier()
    rows, stats = [], {"fc_collections": 0, "fc_contracts_checked": 0, "fc_pairs_pruned": 0}
    for d, ms in groups.items():
        hp = float(haircut_for(fees, hold_days(fees, d, "patient", output_hold_days), haircut))
        hi = float(haircut_for(fees, hold_days(fees, d, "instant", output_hold_days), haircut))
        for st in stattrak_modes:
            opts_all = collection_options(catalog, book, ms, st, fees, min_listings=min_input_listings, pick=pick,
                                          pick_q=pick_q, pick_premium=pick_premium, float_model=float_model)
            for tier in tiers:
                nxt = TIERS[TIERS.index(tier) + 1]
                cols, pools, tabs, vals, ivals = [], {}, {}, {}, {}
                for (c, t), opts in opts_all.items():
                    if t != tier:
                        continue
                    pool = [s for s in idx.get((c, nxt), []) if s.stattrak or not st]
                    if not pool:
                        continue
                    v, _ = output_values_real(pool, book, sell_markets, st, fees, min_output_listings)
                    iv, _ = output_values(pool, book, sell_markets, st, Decimal(0), fees, "instant", 1)
                    if any(o.name not in v for o in pool):
                        continue
                    cols.append(c)
                    pools[c] = pool
                    vals.update({n: {w: float(x) * (1 - hp) for w, x in ws.items()} for n, ws in v.items()})
                    ivals.update({n: {w: float(x) * (1 - hi) for w, x in ws.items()} for n, ws in iv.items()})
                    tabs[c] = (opts, *dp_tables(opts))
                stats["fc_collections"] += len(cols)
                combos = [((c,), (10,)) for c in cols]
                if pairs:
                    combos += [((a, b), (k, 10 - k)) for a, b in combinations(cols, 2) for k in range(1, 10)]
                for cs, ks in combos:
                    gk = dict(zip(cs, ks))
                    pool_union = [o for c in cs for o in pools[c]]
                    bps = breakpoints(pool_union)
                    ev_hi = ev_at(gk, pools, vals, min(bps))
                    floor = sum(tabs[c][3][k][NB] for c, k in gk.items())
                    if ev_hi is None or not np.isfinite(floor) or ev_hi - floor < min_profit:
                        stats["fc_pairs_pruned"] += 1
                        continue
                    stats["fc_contracts_checked"] += 1
                    base = None
                    best = None
                    for A in sorted(bps, reverse=True):
                        bud = min(NB, int(math.floor(10 * A / STEP + 1e-9)))
                        if len(cs) == 1:
                            cost = tabs[cs[0]][3][10][bud]
                            split = (bud,)
                        else:
                            (a, b), (ka, kb) = cs, ks
                            pa = tabs[a][3][ka][:bud + 1]
                            pb = tabs[b][3][kb][bud::-1]
                            tot = pa + pb
                            i = int(np.argmin(tot))
                            cost = float(tot[i])
                            split = (i, bud - i)
                        if not np.isfinite(cost):
                            break
                        ev = ev_at(gk, pools, vals, A)
                        if ev is None:
                            continue
                        if A == 1.0:
                            base = ev - cost
                        prof = ev - cost
                        if best is None or prof > best[0]:
                            best = (prof, A, cost, ev, split)
                    if best is None or base is None:
                        continue
                    prof, A, cost, ev, split = best
                    if not (min_cost <= cost <= max_cost and prof >= min_profit and prof / cost >= min_roi
                            and prof - base >= min_gain * cost):
                        continue
                    items = []
                    for c, sb in zip(cs, split):
                        opts, _best, choice, pref, parg = tabs[c]
                        items += rebuild(opts, choice, gk[c], int(parg[gk[c]][sb]))
                    iev = ev_at(gk, pools, ivals, A)
                    rows.append({"stattrak": st, "tier": tier, "route_input_days": d, "collections": cs, "k": ks,
                                 "A": A, "cost": cost, "ev": ev, "profit": prof, "roi": prof / cost,
                                 "profit_no_target": base, "profit_instant": None if iev is None else iev - cost,
                                 "items": items,
                                 "outputs": [(o.name, _wear(o.min_float + A * (o.max_float - o.min_float)),
                                              round(vals[o.name][_wear(o.min_float + A * (o.max_float - o.min_float))], 2))
                                             for c in cs for o in pools[c]]})
    rows.sort(key=lambda r: -r["profit"])
    stats["fc_rows"] = len(rows)
    return rows[:top_n], stats
