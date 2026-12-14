"""Combination search for TEN_TO_ONE trade-ups (v0.4: + route-aware hold days, Steam-wallet buy route).

Search space: for every input tier and StatTrak mode,
  * single-collection contracts: 10 x one input option;
  * two-collection mixes: k x option A + (10 - k) x option B, k = 1..9.
An "option" is, per collection/tier and wear, the cheapest listing across all allowed BUY platforms
(normal or Souvenir in normal mode), compared on all-in cost = ask x (1 + buyer fee). Its float is assumed
to be the WORST float inside that wear band and the skin's range (conservative).

Outputs are valued per wear at the best allowed SELL platform, net of seller fee and withdrawal fee, after the
hold haircut. Two exit modes:
  patient  = sell at the lowest ask (needs >= min_listings competing listings when counts are known)
  instant  = sell into the highest buy order (needs >= 1 buy order when counts are known)
Stage 1 ranks all combinations with a fast nominal-wear estimate (patient mode, min over 4 model combos).
Stage 2 re-evaluates the best N with the validated engine in BOTH exit modes.

v0.4 routes: buy markets are grouped by `input_protection_days` (7 for items bought on trading sites, which arrive by
trade and cannot be used in a trade-up for 7 days; 0 for Steam-Market purchases, which can be used immediately).
Each group is scanned separately. The hold haircut depends on the total days from purchase to sale:
  days = input_protection_days + output_hold_days + sell_days[mode]
  haircut = max(0, -drift*days) + k*vol*sqrt(days)   (fees.json assumptions.hold_model; capped at 0.5)
unless a fixed haircut is passed. Steam-Market input cost in cash = price x cash_per_price_unit (wallet ratio).
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import math
from itertools import combinations

from . import engine as E
from .catalog import TIERS, WEAR_BANDS, CatSkin

BAND = {c: (lo, hi) for c, lo, hi in WEAR_BANDS}
DEFAULT_TIERS = ("Con", "Ind", "Mil", "Res", "Cla")   # Consumer allowed when the collection has an Industrial tier (USER 2026-11-26)
TARGETS = {"FN": 0.07, "MW": 0.15}


@dataclass(frozen=True)
class Option:
    skin: CatSkin
    wear: str
    price: Decimal       # listing price at the chosen buy market (native currency, before buyer fee)
    rep_float: float
    souvenir: bool = False
    market: str = ""
    cost: Decimal = Decimal(0)   # all-in cost of one unit = price x (1 + buyer fee)


def rep_float(s: CatSkin, wear: str) -> float | None:
    lo, hi = BAND[wear]
    top = s.max_float if wear == "BS" else min(hi - 1e-7, s.max_float)
    bottom = max(lo, s.min_float)
    return top if top >= bottom else None


def _check_currency(fees: dict, markets) -> None:
    cur = {fees["platforms"][m]["currency"] for m in markets}
    if len(cur) != 1:
        raise ValueError(f"all buy/sell markets must share one currency (no FX layer yet): {sorted(markets)}")


def build_options(catalog, book, markets, stattrak: bool, souvenir: bool = True, fees: dict | None = None):
    """(collection, tier) -> cheapest all-in option per wear across `markets`."""
    if isinstance(markets, str):
        markets = [markets]
    pl = (fees or {}).get("platforms", {})
    fee = {m: (1 + Decimal(pl.get(m, {}).get("buyer_fee", "0"))) * Decimal(pl.get(m, {}).get("cash_per_price_unit", "1"))
           for m in markets}
    out: dict[tuple[str, str], list[Option]] = {}
    for (col, tier), skins in catalog.by_collection_tier().items():
        best: dict[str, Option] = {}
        for s in skins:
            if stattrak and not s.stattrak:
                continue
            for w in s.wears():
                f = rep_float(s, w)
                if f is None:
                    continue
                variants = [(False, s.market_hash_name(w, stattrak))]
                if souvenir and not stattrak and s.souvenir:
                    variants.append((True, s.market_hash_name(w, souvenir=True)))
                for is_souv, mhn in variants:
                    for m in markets:
                        p = book.ask(mhn, m)
                        if p is None:
                            continue
                        c = p * fee[m]
                        if w not in best or c < best[w].cost:
                            best[w] = Option(s, w, p, f, is_souv, m, c)
        if best:
            out[(col, tier)] = list(best.values())
    return out


WEAR_ORDER = ("FN", "MW", "FT", "WW", "BS")
REAL_BID_PREMIUM = Decimal("0.10")    # a sale is assumed at most 10% above the best genuine buy order
REAL_NOBID_FACTOR = Decimal("0.85")   # no genuine buy order anywhere: 85% of the cheapest listing


def output_values_real(pool, book, sell_markets, stattrak: bool, fees: dict, min_listings: int,
                       bid_premium: Decimal = REAL_BID_PREMIUM, nobid_factor: Decimal = REAL_NOBID_FACTOR):
    """Realistic exit value (v0.4.4, after the first real snapshot showed absurd thin listings such as a
    StatTrak Printstream WW listed at 16,887 on one site while FT sold for 1,500):
      gross = min(cheapest listing on ANY allowed site, best genuine buy order x (1 + premium))
              or cheapest listing x nobid_factor when there is no genuine buy order;
      needs >= min_listings listings summed over the allowed sites;
      net   = gross after the WORST fee + withdrawal among the allowed sites (we may have to sell anywhere);
      a worse wear is never valued above a better wear of the same skin (outlier guard)."""
    res: dict[str, dict[str, Decimal]] = {}
    where: dict[tuple[str, str], str] = {}
    cash = [m for m in sell_markets if ((fees.get("withdrawal") or {}).get(m) or {}).get("rate") is not None]
    if not cash:
        return res, where
    keep = min((1 - Decimal(fees["platforms"][m]["seller_fee"])) * (1 - Decimal(fees["withdrawal"][m]["rate"]))
               for m in cash)
    for s in pool:
        vals: dict[str, Decimal] = {}
        for w in s.wears():
            mhn = s.market_hash_name(w, stattrak)
            asks = [(book.ask(mhn, m), m) for m in cash if book.ask(mhn, m) is not None]
            if not asks:
                continue
            n = sum((book.sell_count(mhn, m) or 0) for _, m in asks)
            if n < min_listings and any(book.sell_count(mhn, m) is not None for _, m in asks):
                continue
            a_min, m_min = min(asks)
            bids = [book.bid(mhn, m) for m in cash if book.bid(mhn, m) is not None]
            gross = min(a_min, max(bids) * (1 + bid_premium)) if bids else a_min * nobid_factor
            vals[w] = gross * keep
            where[(s.name, w)] = m_min
        best = None
        for w in WEAR_ORDER:
            if w in vals:
                if best is not None and vals[w] > best:
                    vals[w] = best
                best = vals[w]
        if vals:
            res[s.name] = vals
    return res, where


def output_values(pool, book, sell_markets, stattrak: bool, haircut: Decimal, fees: dict, mode: str,
                  min_listings: int):
    if mode == "real":
        v, wh = output_values_real(pool, book, sell_markets, stattrak, fees, min_listings)
        if haircut:
            v = {n: {w: x * (1 - haircut) for w, x in d.items()} for n, d in v.items()}
        return v, wh
    """{skin_name: {wear: net cash value}} at the best allowed sell market; absent = unknown/illiquid/not cash."""
    res: dict[str, dict[str, Decimal]] = {}
    where: dict[tuple[str, str], str] = {}
    for s in pool:
        for w in s.wears():
            mhn = s.market_hash_name(w, stattrak)
            best = None
            for m in sell_markets:
                pf = fees["platforms"][m]
                wd = (fees.get("withdrawal") or {}).get(m) or {}
                if wd.get("rate") is None:
                    continue                      # proceeds not withdrawable -> not cash (e.g. Steam Wallet)
                if mode == "patient":
                    p, n, need = book.ask(mhn, m), book.sell_count(mhn, m), min_listings
                else:
                    p, n, need = book.bid(mhn, m), book.bid_count(mhn, m), 1
                if p is None or (n is not None and n < need):
                    continue
                v = p * (1 - Decimal(pf["seller_fee"])) * (1 - Decimal(wd["rate"])) * (1 - haircut)
                if best is None or v > best[0]:
                    best = (v, m)
            if best:
                res.setdefault(s.name, {})[w] = best[0]
                where[(s.name, w)] = best[1]
    return res, where


def _wear(x: float) -> str:
    for c, _lo, hi in WEAR_BANDS:
        if x < hi:
            return c
    return "BS"


def route_groups(fees: dict, buy_markets) -> dict[int, list[str]]:
    """input_protection_days -> buy markets with that delay before the items can be used in a trade-up."""
    g: dict[int, list[str]] = {}
    for m in buy_markets:
        d = int(fees["platforms"][m].get("input_protection_days", 7))
        g.setdefault(d, []).append(m)
    return dict(sorted(g.items()))


def hold_days(fees: dict, input_days: int, mode: str, output_hold_days: int | None = None) -> int:
    """Days from buying the inputs to selling the output. Output hold depends on the route (user-confirmed
    2026-11-26): trading-site inputs wait 7 days, output sellable at once; Steam-Market inputs usable at once,
    output held 7 days."""
    hm = fees["assumptions"]["hold_model"]
    if output_hold_days is None:
        by = hm.get("output_hold_days_by_route", {})
        out = by.get(str(int(input_days)), hm.get("output_hold_days", 7))
    else:
        out = output_hold_days
    return int(input_days) + int(out) + int(hm["sell_days"][mode])


def haircut_for(fees: dict, days: int, fixed: Decimal | None = None) -> Decimal:
    if fixed is not None:
        return fixed
    hm = fees["assumptions"]["hold_model"]
    h = max(0.0, -float(hm["drift_per_day"]) * days) + float(hm["k"]) * float(hm["vol_per_day"]) * math.sqrt(days)
    return Decimal(str(round(min(h, 0.5), 6)))


def quick_min_ev(groups, pools, oprices, cost: Decimal, factor: float = 1.0) -> float | None:
    """groups: [(collection, Option, k)]. Nominal-wear EV (values already net), min over the 4 model combos."""
    raw = sum(o.rep_float * k for _, o, k in groups) / 10
    norm = sum((o.rep_float - o.skin.min_float) / (o.skin.max_float - o.skin.min_float) * k for _, o, k in groups) / 10
    kc: dict[str, int] = {}
    for c, _, k in groups:
        kc[c] = kc.get(c, 0) + k
    tickets = sum(k * len(pools[c]) for c, k in kc.items())
    best = None
    for avg in (raw, norm):
        share = pooled = 0.0
        for c, k in kc.items():
            n = len(pools[c])
            for s in pools[c]:
                f = s.min_float + avg * (s.max_float - s.min_float)
                p = oprices.get(s.name, {}).get(_wear(f))
                if p is None:
                    return None
                share += (k / 10) / n * float(p)
                pooled += k / tickets * float(p)
        m = min(share, pooled) * factor - float(cost)
        best = m if best is None else min(best, m)
    return best


def to_engine(groups, pools, stattrak: bool):
    inputs, next_tier = [], {}
    for c, o, k in groups:
        sk = E.Skin(o.skin.name, o.skin.tier, c, o.skin.min_float, o.skin.max_float)
        inputs += [E.Input(sk, o.rep_float, stattrak=stattrak, souvenir=o.souvenir)] * k
        next_tier[c] = [E.Skin(s.name, s.tier, c, s.min_float, s.max_float) for s in pools[c]]
    return inputs, next_tier


def float_targets(groups, pools) -> str:
    """For each better output wear: the max input float (per input skin) that puts EVERY possible output below the
    threshold under the NORMALIZED model, assuming every input sits at the same normalized position."""
    outs = [s for c in dict.fromkeys(c for c, _, _ in groups) for s in pools[c]]
    parts = []
    for name, t in TARGETS.items():
        if any(o.min_float >= t for o in outs):
            continue
        a = min(1.0 if o.max_float < t else (t - o.min_float) / (o.max_float - o.min_float) for o in outs) - 1e-6
        seen = []
        for _, o, _ in groups:
            if o.skin.name in seen:
                continue
            seen.append(o.skin.name)
            cur = (o.rep_float - o.skin.min_float) / (o.skin.max_float - o.skin.min_float)
            if cur <= a:
                parts.append(f"all-{name}: {o.skin.name} any float in {o.wear}")
            elif a > 0:
                parts.append(f"all-{name}: {o.skin.name} float <= {o.skin.min_float + a * (o.skin.max_float - o.skin.min_float):.4f}")
    return "; ".join(parts)


def scan(catalog, book, buy_markets, sell_markets, fees: dict, haircut: Decimal | None = None,
         eps: float = 1e-6, top_n: int = 300, stattrak_modes=(False, True), tiers=DEFAULT_TIERS,
         souvenir: bool = True, min_listings: int = 3, output_hold_days: int | None = None,
         valuation: str = "real"):
    """haircut=None -> route/day-based hold model; a Decimal -> that fixed haircut everywhere (v0.3 behaviour)."""
    if isinstance(buy_markets, str):
        buy_markets = [buy_markets]
    if isinstance(sell_markets, str):
        sell_markets = [sell_markets]
    _check_currency(fees, list(buy_markets) + list(sell_markets))
    idx = catalog.by_collection_tier()
    groups = route_groups(fees, buy_markets)
    hc = {(d, mode): haircut_for(fees, hold_days(fees, d, mode, output_hold_days), haircut)
          for d in groups for mode in ("patient", "instant")}
    stats = {"stage1_evaluated": 0, "stage1_skipped_missing_price": 0,
             "routes": {f"input_days={d}": {"buy": ms, "haircut_patient": str(hc[(d, 'patient')]),
                                            "haircut_instant": str(hc[(d, 'instant')]),
                                            "days_patient": hold_days(fees, d, "patient", output_hold_days),
                                            "days_instant": hold_days(fees, d, "instant", output_hold_days)}
                        for d, ms in groups.items()}}
    stage1 = []
    for st in stattrak_modes:
        opts_by_route = {d: build_options(catalog, book, ms, st, souvenir=souvenir, fees=fees) for d, ms in groups.items()}
        for tier in tiers:
            nxt = TIERS[TIERS.index(tier) + 1] if tier in TIERS[:-1] else None  # index into TIERS, not `tiers`
            all_cols = {c for o in opts_by_route.values() for (c, t) in o if t == tier and idx.get((c, nxt))}
            pools = {c: [s for s in idx[(c, nxt)] if (s.stattrak or not st)] for c in all_cols}
            vals = {"patient": ({}, {}), "instant": ({}, {})}
            for mode in vals:
                for c in all_cols:
                    if not pools[c]:
                        continue
                    vm = valuation if mode == "patient" else mode
                    v, wh = output_values(pools[c], book, sell_markets, st, Decimal(0), fees, vm, min_listings)
                    vals[mode][0].update(v)
                    vals[mode][1].update(wh)
            for d, opts in opts_by_route.items():
                cols = sorted(c for (c, t) in opts if t == tier and c in pools and pools[c])
                fp = 1.0 - float(hc[(d, "patient")])
                combos = [[(c, o, 10)] for c in cols for o in opts[(c, tier)]]
                for a, b in combinations(cols, 2):
                    for oa in opts[(a, tier)]:
                        for ob in opts[(b, tier)]:
                            for k in range(1, 10):
                                combos.append([(a, oa, k), (b, ob, 10 - k)])
                for g in combos:
                    cost = sum(o.cost * k for _, o, k in g)
                    s1 = quick_min_ev(g, pools, vals["patient"][0], cost, fp)
                    stats["stage1_evaluated"] += 1
                    if s1 is None:
                        stats["stage1_skipped_missing_price"] += 1
                        continue
                    stage1.append((s1, st, tier, g, cost, pools, vals, d))
    stage1.sort(key=lambda t: -t[0])
    results = []
    for s1, st, tier, g, cost, pools, vals, d in stage1[:top_n]:
        inputs, nt = to_engine(g, pools, st)
        rec = {"stattrak": st, "tier": tier, "groups": g, "cost": cost, "stage1": s1,
               "route_input_days": d,
               "souvenir_inputs": any(o.souvenir for _, o, _ in g),
               "buy_markets_used": sorted({o.market for _, o, _ in g}),
               "phased_outputs": sorted({o.name for c in nt for o in pools[c] if o.name in catalog.phased}),
               "float_targets": float_targets(g, pools)}
        for mode in ("patient", "instant"):
            v, where = vals[mode]
            h = hc[(d, mode)]
            pr = {o.skin_id: {w: p * (1 - h) for w, p in v[o.skin_id].items()}
                  for c in nt for o in nt[c] if o.skin_id in v}
            try:
                r = E.evaluate(inputs, nt, pr, cost, fee_rate=Decimal(0), eps=eps)
                used = sorted({where[(row["skin_id"], w)] for c in r["combos"].values() for row in c["rows"]
                               for w in row["valuation_wears"] if (row["skin_id"], w) in where})
                rec[mode] = {"status": r["conservative_bound"]["status"], "bound": r["conservative_bound"]["ev_net"],
                             "result": r, "sell_markets_used": used, "haircut": h,
                             "days": hold_days(fees, d, mode, output_hold_days)}
            except E.EngineError as e:
                rec[mode] = {"status": f"ENGINE_REJECT:{e}", "bound": None, "result": None, "sell_markets_used": [],
                             "haircut": h, "days": hold_days(fees, d, mode, output_hold_days)}
        rec["status"] = rec["patient"]["status"]
        rec["bound"] = rec["patient"]["bound"]
        rec["result"] = rec["patient"]["result"]
        results.append(rec)
    results.sort(key=lambda x: (x.get("bound") is None, -(x.get("bound") or 0)))
    stats["stage2_evaluated"] = min(top_n, len(stage1))
    return results, stats
