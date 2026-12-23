"""Global contract optimiser (v0.6).

Model (CS2 since 2025-10-23; user-accepted): normalized float, collection-share probability.
With n inputs (10, or 5 for knives), P(output o of collection c) = (n_c / n) / |pool_c|, so

    profit = sum_i ( v_{c_i}(A) - p_i ),      v_c(A) = mean_{o in pool_c} V_o(wear of o at A) / n

Every input contributes its own collection's "value per slot" at the common average position A, minus its
price. The inputs are coupled ONLY through the float budget  sum_i a_i <= n * A.  So for each candidate A (a
breakpoint of any collection) the best contract over ALL offers of that rarity is one small knapsack:

    maximise  sum_i s_i,  s_i = v_{c_i}(A) - (1 + r) * p_i     subject to  sum_i a_i <= n * A,  exactly n items

r is the hurdle (0 -> maximum profit; 0.10 -> best contract that still clears 10% ROI).
Steps per A: prune dominated offers -> unconstrained top-n (optimal if it fits the budget) -> Lagrangian upper
bound (skip if it cannot beat the threshold) -> exact sparse DP on a float grid (weights rounded UP, so a
reported contract always satisfies the budget).

An offer is anything buyable: a band-level quote (cheapest listing of a wear band, float assumed the WORST of the
band) or one real listing with its exact float (listing-level data, e.g. CSFloat). Mixed freely.
"""
from __future__ import annotations

import bisect
import math
from dataclasses import dataclass, field
from decimal import Decimal

from .catalog import TIERS, WEAR_BANDS
from .listings import unique_listings
from .search import output_values, rep_float

BAND_LO = {c: lo for c, lo, _hi in WEAR_BANDS}
GRID = 2000          # float-position grid for the exact DP (weights rounded up)


def wear_at(x: float) -> str:
    for c, _lo, hi in WEAR_BANDS:
        if x < hi:
            return c
    return "BS"


def pool_breakpoints(pool) -> list[float]:
    out = {1.0}
    for o in pool:
        r = o.max_float - o.min_float
        for t in (0.07, 0.15, 0.38, 0.45):
            a = (t - o.min_float) / r - 1e-4
            if 0 < a < 1:
                out.add(round(a, 6))
    return sorted(out)


@dataclass(frozen=True)
class Offer:
    cid: str            # collection
    skin: str           # base skin name
    a: float            # normalized float position in [0, 1]
    price: float        # all-in cash cost of one unit
    qty: int            # units available at this price (capped at n by the solver)
    label: str          # human-readable: wear band or exact float, market
    flt: float = 0.0    # (assumed) float
    souvenir: bool = False
    exact: bool = False  # True: one real listing with a known float
    est: bool = False    # True: price is an ESTIMATE of the second price level (depth model), not a quote
    floor: float = 0.0   # cheapest quote of this skin / wear / variant on any buy market


@dataclass
class Contract:
    A: float
    profit: float
    cost: float
    value: float
    items: list = field(default_factory=list)     # [(Offer, count)]
    stattrak: bool = False
    tier: str = ""
    outcomes: list = field(default_factory=list)  # [(prob, net value, skin, wear)]

    @property
    def roi(self) -> float:
        return self.profit / self.cost if self.cost > 0 else 0.0

    @property
    def p_profit(self) -> float:
        return sum(p for p, v, *_ in self.outcomes if v > self.cost)

    @property
    def worst(self) -> float:
        return min((v for _, v, *_ in self.outcomes), default=0.0) - self.cost

    @property
    def a_sum(self) -> float:
        return sum(o.a * k for o, k in self.items)

    def key(self):
        return tuple(sorted((o.cid, o.skin, o.label, k) for o, k in self.items))


def prune(scored, n: int):
    """scored: [(s, Offer)] -> offers that can be part of an optimal n-set. An offer is dropped when at least n
    units exist with score >= its score and a <= its a (qty-aware)."""
    scored = sorted(scored, key=lambda t: (-t[0], t[1].a))
    kept, a_units = [], []
    for s, o in scored:
        if bisect.bisect_right(a_units, o.a) >= n:
            continue
        kept.append((s, o))
        for _ in range(min(o.qty, n)):
            bisect.insort(a_units, o.a)
    return kept


def _top_n(scored, n: int, lam: float = 0.0):
    """Best n units by (s - lam * a). -> (sum of adjusted score, sum a, [(s, Offer, count)])"""
    order = sorted(scored, key=lambda t: -(t[0] - lam * t[1].a))
    left, tot, asum, pick = n, 0.0, 0.0, []
    for s, o in order:
        k = min(o.qty, left)
        if k <= 0:
            continue
        tot += (s - lam * o.a) * k
        asum += o.a * k
        pick.append((s, o, k))
        left -= k
        if not left:
            return tot, asum, pick
    return None


def _dp(scored, n: int, cap: float, lb: float = -1e300):
    """Exact: max sum s with exactly n units and sum ceil(a*GRID) <= floor(cap*GRID). -> (best, [(s, Offer, k)])
    Bounded knapsack; each state carries its own immutable pick chain, so backtracking is always consistent.
    lb: a value already achieved elsewhere. Offers are taken in falling score order, so a partial set with k units
    and score sc can end at most at sc + (n-k) * (current score); partial sets that cannot reach lb are skipped.
    With lb set the result is exact whenever the optimum is >= lb, and may be None otherwise."""
    W = int(math.floor(cap * GRID + 1e-9))
    scored = sorted(scored, key=lambda t: -t[0])
    states = [dict() for _ in range(n + 1)]   # states[k][w] = (score, chain); chain = (idx, j, previous chain)
    states[0][0] = (0.0, None)
    for idx, (s, o) in enumerate(scored):
        w1 = int(math.ceil(o.a * GRID - 1e-9))
        q = min(o.qty, n)
        new = [dict() for _ in range(n + 1)]
        for k in range(n):
            st = states[k]
            if not st:
                continue
            need = lb - (n - k) * s - 1e-7
            dead = 0
            for w, (sc, chain) in st.items():
                if sc < need:
                    dead += 1
                    continue
                for j in range(1, q + 1):
                    k2, w2 = k + j, w + j * w1
                    if k2 > n or w2 > W:
                        break
                    v = sc + s * j
                    cur = new[k2].get(w2)
                    if cur is None or v > cur[0]:
                        new[k2][w2] = (v, (idx, j, chain))
            if dead > 32 and dead * 2 > len(st):          # later offers score even lower: these never come back
                states[k] = {w: v for w, v in st.items() if v[0] >= need}
        for k in range(1, n + 1):
            st = states[k]
            for w, val in new[k].items():
                cur = st.get(w)
                if cur is None or val[0] > cur[0]:
                    st[w] = val
            if len(st) > 128:                 # keep only states that improve the score as the weight grows
                best, keep = -1e300, {}
                for w in sorted(st):
                    if st[w][0] > best + 1e-12:
                        best = st[w][0]
                        keep[w] = st[w]
                states[k] = keep
    if not states[n]:
        return None
    best, chain = max(states[n].values(), key=lambda t: t[0])
    pick = []
    while chain is not None:
        idx, j, chain = chain
        pick.append((scored[idx][0], scored[idx][1], j))
    return best, pick


def best_at(scored, n: int, A: float, threshold: float = -1e300):
    """Best n-set for scores `scored` under sum a <= n*A. -> (score sum, [(s, Offer, k)]) or None."""
    cap = n * A + 1e-12
    sc = prune(scored, n)
    if sum(min(o.qty, n) for _, o in sc) < n:
        return None
    t = _top_n(sc, n)
    if t is None:
        return None
    tot, asum, pick = t
    if tot < threshold:
        return None                      # even without the float budget it is not good enough
    if asum <= cap:
        return tot, pick
    # Lagrangian upper bound: min over lam of [max sum (s - lam a)] + lam * cap  (valid for every lam >= 0)
    lo, hi = 0.0, 1.0
    f = lambda lam: (_top_n(sc, n, lam)[0] + lam * cap)
    while _top_n(sc, n, hi)[1] > cap and hi < 1e7:
        hi *= 4
    feas_hi = hi
    for _ in range(40):
        m1, m2 = lo + (hi - lo) / 3, hi - (hi - lo) / 3
        if f(m1) <= f(m2):
            hi = m2
        else:
            lo = m1
    lam = lo if f(lo) <= f(hi) else hi
    if f(lam) < threshold:
        return None
    W = int(math.floor(cap * GRID + 1e-9))
    wt = lambda o: int(math.ceil(o.a * GRID - 1e-9))
    sc = [(s, o) for s, o in sc if wt(o) <= W]
    # Incumbent: the best grid-feasible "top n at multiplier lam" found while closing in on the smallest
    # multiplier that respects the budget.
    inc_val, inc_pick = -1e300, None
    a_, b_ = lam, feas_hi
    for it in range(24):
        m = b_ if it == 0 else (a_ + b_) / 2
        t = _top_n(sc, n, m)
        if t is None:
            break
        if sum(wt(o) * k for _s, o, k in t[2]) <= W:
            val = sum(s_ * k for s_, _o, k in t[2])
            if val > inc_val:
                inc_val, inc_pick = val, t[2]
            b_ = m
        else:
            a_ = m
    # Reduced-cost fixing (exact): with grid weights, UB(lam) = sum of the n best (s - lam w/G) + lam W/G bounds
    # every grid-feasible set; a set forced to contain offer i is bounded by UB - r_n + r_i. Offers whose bound is
    # below the incumbent (or the threshold) cannot be in a better solution and are dropped before the DP.
    def fix(sc):
        floor_val = max(inc_val, threshold)
        if floor_val <= -1e299:
            return sc
        for l in {lam, b_}:
            r = sorted(((s_ - l * wt(o) / GRID, o.qty) for s_, o in sc), reverse=True)
            left, top_sum, r_n = n, 0.0, None
            for adj, q in r:
                k = min(q, left)
                top_sum += adj * k
                left -= k
                if not left:
                    r_n = adj
                    break
            if r_n is None:
                break
            ubg = top_sum + l * W / GRID
            sc = [(s_, o) for s_, o in sc if ubg - r_n + min(r_n, s_ - l * wt(o) / GRID) >= floor_val - 1e-7]
        return sc

    sc = fix(sc)
    # Core step, only if the greedy incumbent left a large problem: an exact DP on the ~40 best offers by adjusted
    # score is cheap and nearly always already optimal; its value is a much stronger incumbent for a second fixing.
    core_n = max(4 * n, 40)
    if len(sc) > core_n:
        core = sorted(sc, key=lambda t: -(t[0] - b_ * wt(t[1]) / GRID))[:core_n]
        if sum(min(o.qty, n) for _, o in core) >= n:
            rc = _dp(core, n, cap, max(inc_val, threshold))
            if rc is not None and rc[0] > inc_val:
                inc_val, inc_pick = rc
                sc = fix(sc)
    res = _dp(sc, n, cap, max(inc_val, threshold)) if sum(min(o.qty, n) for _, o in sc) >= n else None
    if inc_pick is not None and (res is None or res[0] < inc_val - 1e-9):
        return inc_val, inc_pick
    return res


def price_sd(value: float, hm: dict, days: float) -> float:
    """Relative price standard deviation of an item worth `value` over `days` (calibrated by price band)."""
    bins = hm.get("sd_7d_by_price_cny")
    if bins:
        for k, sd in bins.items():
            lo, hi = k.split("-")
            if value >= float(lo) and (hi == "inf" or value < float(hi)):
                return float(sd) * math.sqrt(days / 7.0)
    return float(hm["vol_per_day"]) * math.sqrt(days)


def risk_stats(c: "Contract", hm: dict, days: float) -> dict:
    """Two independent risks of one contract: which output you draw (lottery) and where prices go while you hold.
    Price moves of the possible outputs are treated as fully correlated (conservative)."""
    mean = sum(p * v for p, v, *_ in c.outcomes)
    var_lottery = sum(p * (v - mean) ** 2 for p, v, *_ in c.outcomes)
    sd_price = sum(p * v * price_sd(v, hm, days) for p, v, *_ in c.outcomes)
    sd_total = math.sqrt(var_lottery + sd_price ** 2)
    return {"sd_lottery": math.sqrt(var_lottery), "sd_price": sd_price, "sd_total": sd_total,
            "snr": c.profit / sd_total if sd_total > 0 else 0.0,
            "profit_minus_1sd_price": c.profit - sd_price,
            "daily_return_pct": 100.0 * c.profit / c.cost / days if c.cost > 0 and days > 0 else 0.0}


class Group:
    """One rarity tier x StatTrak mode: offers of every collection plus the value-per-slot function."""

    def __init__(self, tier: str, stattrak: bool, n: int = 10):
        self.tier, self.stattrak, self.n = tier, stattrak, n
        self.offers: list[Offer] = []
        self.pools: dict[str, list] = {}
        self.vals: dict[str, dict[str, float]] = {}      # output skin -> wear -> net value
        self.factor = 1.0                                # (1 - drift haircut)
        self._vc: dict[tuple[str, float], float | None] = {}

    def v(self, cid: str, A: float):
        key = (cid, A)
        if key not in self._vc:
            tot, pool = 0.0, self.pools.get(cid) or []
            for o in pool:
                p = self.vals.get(o.name, {}).get(wear_at(o.min_float + A * (o.max_float - o.min_float)))
                if p is None:
                    tot = None
                    break
                tot += p
            self._vc[key] = None if (tot is None or not pool) else tot * self.factor / len(pool) / self.n
        return self._vc[key]

    def candidates(self) -> list[float]:
        cids = {o.cid for o in self.offers}
        return sorted({a for c in cids for a in pool_breakpoints(self.pools.get(c) or [])})

    def outcomes(self, items, A: float):
        kc: dict[str, int] = {}
        for o, k in items:
            kc[o.cid] = kc.get(o.cid, 0) + k
        out = []
        for c, k in kc.items():
            pool = self.pools[c]
            for s in pool:
                w = wear_at(s.min_float + A * (s.max_float - s.min_float))
                out.append((k / self.n / len(pool), self.vals[s.name][w] * self.factor, s.name, w))
        return out

    def solve(self, hurdle: float = 0.0, min_profit: float = 0.0, min_cost: float = 0.0, max_cost: float = 1e18,
              top: int = 50, collections: set | None = None) -> list[Contract]:
        """Best contract at every candidate A, filtered and de-duplicated, best first (by profit at hurdle 0)."""
        found: dict[tuple, Contract] = {}
        offers = [o for o in self.offers if collections is None or o.cid in collections]
        for A in self.candidates():
            scored = []
            for o in offers:
                v = self.v(o.cid, A)
                if v is None or o.a > min(1.0, self.n * A):
                    continue
                scored.append((v - (1 + hurdle) * o.price, o))
            r = best_at(scored, self.n, A, threshold=0.0 if hurdle > 0 else min_profit)
            if r is None:
                continue
            _tot, pick = r
            items = [(o, k) for _s, o, k in pick]
            cost = sum(o.price * k for o, k in items)
            value = sum(self.v(o.cid, A) * k for o, k in items)
            c = Contract(A, value - cost, cost, value, items, self.stattrak, self.tier, self.outcomes(items, A))
            if c.profit < min_profit or not (min_cost <= cost <= max_cost) or (hurdle > 0 and c.roi < hurdle - 1e-9):
                continue
            k = c.key()
            if k not in found or c.profit > found[k].profit:
                found[k] = c
        return sorted(found.values(), key=lambda c: -c.profit)[:top]


def pool_values(pool, book, sell_markets, stattrak: bool, fees: dict, vm: str = "real",
                min_output_listings: int = 3) -> dict[str, dict[str, float]]:
    """Net value of every output of a pool by wear; a worse wear is never valued above a better one (outlier guard)."""
    v, _ = output_values(pool, book, sell_markets, stattrak, Decimal(0), fees, vm, min_output_listings)
    out = {}
    for k, d in v.items():
        fv, cap = {}, None
        for w in ("FN", "MW", "FT", "WW", "BS"):
            if w in d:
                x = float(d[w])
                cap = x if cap is None else min(cap, x)
                fv[w] = cap
        out[k] = fv
    return out


def build_groups(catalog, book, buy_markets, sell_markets, fees: dict, valuation: str = "real",
                 min_output_listings: int = 3, min_input_listings: int = 1, souvenir: bool = True,
                 drift_haircut: float = 0.0, tiers=TIERS[:-1], stattrak_modes=(False, True),
                 listings: list[dict] | None = None, band_offers: bool = True,
                 float_assumption: str = "worst", depth: str = "ladder", depth_frac: float = 0.10,
                 depth_step: float = 0.15, unknown_count_qty: int = 10, sell_book=None) -> list[Group]:
    """Band-level offers from a price book (+ optional listing-level offers).
    float_assumption: "worst" = a band quote is assumed to sit at the worst float of its band (safe to buy
    blind); "best" = at the best float of its band (an UPPER BOUND on what picking floats could achieve: no
    listing is cheaper than the band floor and none has a better float than the band minimum).
    depth: a snapshot gives only the cheapest price and the number of listings per market, not the price of the
    2nd..10th unit. "floor" assumes 10 units at the cheapest price (optimistic; first real check, StatTrak AUG
    Fleet Flock FT on 2026-11-28: 33 listings, only 3 near the floor, the 4th at +18%). "ladder" (default): on each
    market only round(depth_frac x listings) units (at least 1) cost the quoted price; further units are an
    ESTIMATE at cheapest x (1 + depth_step), flagged est=True. Both numbers are placeholders to be calibrated.
    unknown_count_qty: units assumed available at the quote when a market gives no listing count (history has
    none): 10 = optimistic, 3 = the first real depth check. sell_book: optional separate price book for valuing
    the outputs (e.g. a smoothed history book), default = book.
    listings: [{"skin": base name, "stattrak": bool, "souvenir": bool, "float": x, "price": cash CNY, "src": str,
    optional "covers": market name or "*"}]"""
    idx = catalog.by_collection_tier()
    pl = fees.get("platforms", {})
    mult = {m: (1 + float(pl.get(m, {}).get("buyer_fee", "0"))) * float(pl.get(m, {}).get("cash_per_price_unit", "1"))
            for m in buy_markets}
    vm = "real" if valuation == "real" else "patient"
    by_name = {s.name: s for s in catalog.skins}
    # a listing with "covers": "<market>" (or "*") says: for this item the real cheapest listings of that market
    # are in hand, so the band quote / estimated ladder of that market is dropped (no double counting of depth)
    listings = unique_listings(listings or [])
    covered = set()
    for L in listings:
        s = by_name.get(L["skin"])
        if s is not None and L.get("covers") and s.min_float <= float(L["float"]) <= s.max_float:
            covered.add((s.market_hash_name(wear_at(float(L["float"])), bool(L.get("stattrak")),
                                            bool(L.get("souvenir")) and not L.get("stattrak")), L["covers"]))
    groups = []
    for st in stattrak_modes:
        for tier in tiers:
            nxt = TIERS[TIERS.index(tier) + 1]
            g = Group(tier, st)
            g.factor = 1.0 - drift_haircut
            for (col, t), skins in idx.items():
                if t != tier:
                    continue
                pool = [o for o in idx.get((col, nxt), []) if o.stattrak or not st]
                if not pool:
                    continue
                g.pools[col] = pool
                g.vals.update(pool_values(pool, sell_book or book, sell_markets, st, fees, vm, min_output_listings))
                if not band_offers:
                    continue
                for s in skins:
                    if st and not s.stattrak:
                        continue
                    rng = s.max_float - s.min_float
                    for w in s.wears():
                        f = rep_float(s, w)
                        if f is None:
                            continue
                        if float_assumption == "best":
                            f = max(BAND_LO[w], s.min_float)
                        variants = [(False, s.market_hash_name(w, st))]
                        if souvenir and not st and s.souvenir:
                            variants.append((True, s.market_hash_name(w, souvenir=True)))
                        for is_souv, mhn in variants:
                            quotes = []
                            for m in buy_markets:
                                p = book.ask(mhn, m)
                                if p is None or (mhn, m) in covered or (mhn, "*") in covered:
                                    continue
                                cnt = book.sell_count(mhn, m)
                                if cnt is not None and cnt < min_input_listings:
                                    continue
                                quotes.append((float(p) * mult[m], m, cnt))
                            if not quotes:
                                continue
                            quotes.sort()
                            a_pos = (f - s.min_float) / rng
                            tag = f"{'纪念品 ' if is_souv else ''}{w} 档@"
                            floor = quotes[0][0]
                            if depth == "floor":
                                c, m, cnt = quotes[0]
                                g.offers.append(Offer(col, s.name, a_pos, c, 10 if cnt is None else max(1, min(10, cnt)),
                                                      tag + m, f, is_souv, floor=floor))
                                continue
                            have = 0
                            for c, m, cnt in quotes:
                                q = unknown_count_qty if cnt is None else max(1, min(10, int(round(cnt * depth_frac))))
                                have += q
                                g.offers.append(Offer(col, s.name, a_pos, c, q, tag + m, f, is_souv, floor=floor))
                            if have < 10:
                                g.offers.append(Offer(col, s.name, a_pos, floor * (1 + depth_step), 10,
                                                      tag + "估计第二档", f, is_souv, est=True, floor=floor))
            for L in listings:
                s = by_name.get(L["skin"])
                if s is None or s.tier != tier or bool(L.get("stattrak")) != st or s.collection not in g.pools:
                    continue
                if L.get("souvenir") and st:
                    continue
                f = float(L["float"])
                if not (s.min_float <= f <= s.max_float):
                    continue
                g.offers.append(Offer(s.collection, s.name, (f - s.min_float) / (s.max_float - s.min_float),
                                      float(L["price"]), 1, f"{'纪念品 ' if L.get('souvenir') else ''}浮漂 {f:.5f}"
                                      f"@{L.get('src', '?')}", f, bool(L.get("souvenir")), True))
            if g.offers:
                groups.append(g)
    return groups
