"""FIVE_COVERT_TO_GOLD contracts (5 Covert weapon skins -> a knife or gloves from the inputs' case pool).

Rule (ledger R13 / G5, grade A): 5 Covert items of the same StatTrak status -> one rare special item from the
case(s) the inputs' collections drop from. StatTrak inputs -> StatTrak knife (gloves have no StatTrak version, so
StatTrak contracts whose pool contains gloves are skipped: behaviour UNKNOWN).
Probability and float use the same two-by-two model set as TEN_TO_ONE (not officially confirmed):
  PROB_COLLECTION_SHARE: P(collection) = k/5, uniform inside that collection's pool
  PROB_POOLED:           every pool item gets k tickets (k = inputs from its collection)
  FLOAT_RAW / FLOAT_NORMALIZED: average of 5 input floats (raw or range-normalised) mapped into the output range
Wear boundaries: like the engine, an output within eps of a wear boundary is valued at the cheaper wear.
Vanilla knives have no float and one price. Doppler-type finishes are priced by their plain market name (no
phase): flagged PHASED_PRICE_UNRELIABLE.
Pool mapping: collection -> special-item crates of its Covert skins (ByMykel `crates`); collections with no such
crate (map, armory, operation collections) cannot make this contract.
"""
from __future__ import annotations

import json
import math
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from itertools import combinations
from pathlib import Path

from . import engine as E
from .catalog import WEAR_BANDS, WEAR_NAMES
from .search import build_options, haircut_for, hold_days, output_values, route_groups, _check_currency

N_IN = 5


@dataclass(frozen=True)
class Special:
    name: str                 # "★ Karambit | Doppler" or vanilla "★ Karambit"
    kind: str                 # "Knives" / "Gloves"
    min_float: float | None   # None for vanilla
    max_float: float | None
    stattrak: bool
    crates: frozenset
    phased: bool = False

    @property
    def vanilla(self) -> bool:
        return self.min_float is None

    def wears(self) -> list[str]:
        if self.vanilla:
            return ["--"]
        out = []
        for code, lo, hi in WEAR_BANDS:
            if self.min_float < hi and self.max_float >= lo and not (code != "BS" and self.max_float == lo):
                out.append(code)
        return out

    def market_hash_name(self, wear: str, stattrak: bool = False, souvenir: bool = False) -> str:
        if souvenir:
            raise ValueError("no Souvenir knives/gloves")
        base = self.name
        if stattrak:
            base = base.replace("★ ", "★ StatTrak™ ", 1)
        return base if self.vanilla else f"{base} ({WEAR_NAMES[wear]})"

    def market_hash_names(self) -> list[str]:
        out = [self.market_hash_name(w) for w in self.wears()]
        if self.stattrak:
            out += [self.market_hash_name(w, stattrak=True) for w in self.wears()]
        return out


def load_specials(path) -> list[Special]:
    data = json.loads(Path(path).read_bytes())
    by: dict[str, Special] = {}
    for x in data:
        n = x.get("name", "")
        if not n.startswith("★"):
            continue
        crates = frozenset(c["name"] for c in x.get("crates") or [])
        mn, mx = x.get("min_float"), x.get("max_float")
        sp = Special(n, (x.get("category") or {}).get("name", ""), None if mn is None else float(mn),
                     None if mx is None else float(mx), bool(x.get("stattrak")), crates, bool(x.get("phase")))
        if n in by:   # phase variants share one market name: merge crates, keep phased flag
            o = by[n]
            sp = Special(n, o.kind, o.min_float, o.max_float, o.stattrak or sp.stattrak, o.crates | crates, True)
        by[n] = sp
    return sorted(by.values(), key=lambda s: s.name)


def collection_pools(path, specials: list[Special]) -> dict[str, list[Special]]:
    """collection name -> rare special items obtainable from it (via the special-item crates of its Covert skins)."""
    data = json.loads(Path(path).read_bytes())
    special_crates = {c for s in specials for c in s.crates}
    col_crates: dict[str, set] = defaultdict(set)
    for x in data:
        if (x.get("rarity") or {}).get("id") != "rarity_ancient_weapon" or x.get("name", "").startswith("★"):
            continue
        for c in x.get("collections") or []:
            col_crates[c["name"]] |= {cr["name"] for cr in x.get("crates") or []} & special_crates
    return {col: [s for s in specials if s.crates & cr] for col, cr in sorted(col_crates.items()) if cr}


def _avg(groups, model: str) -> float:
    if model == "FLOAT_RAW_AVERAGE_V1":
        return math.fsum(o.rep_float * k for _, o, k in groups) / N_IN
    return math.fsum((o.rep_float - o.skin.min_float) / (o.skin.max_float - o.skin.min_float) * k
                     for _, o, k in groups) / N_IN


def evaluate_knife(groups, pools, values, cost: Decimal, eps: float = 1e-6, factor: Decimal = Decimal(1)):
    """groups: [(collection, Option, k)] with sum k == 5. values: {name: {wear: net cash}} (wear '--' for vanilla).
    Returns per-model results and the conservative bound (min over the 4 models), or UNKNOWN if a price is missing."""
    if sum(k for _, _, k in groups) != N_IN:
        raise E.EngineError("INPUT_COUNT")
    kc: dict[str, int] = defaultdict(int)
    for c, _, k in groups:
        kc[c] += k
    combos = {}
    for fm in E.FLOAT_MODELS:
        a = _avg(groups, fm)
        for pm in E.PROB_MODELS:
            rows, ev, complete, pp = [], Decimal(0), True, Decimal(0)
            tickets = sum(k * len(pools[c]) for c, k in kc.items())
            agg: dict[str, Decimal] = defaultdict(Decimal)   # same item reachable from two collections
            for c, k in kc.items():
                for s in pools[c]:
                    p = Decimal(k) / N_IN / len(pools[c]) if pm == "PROB_COLLECTION_SHARE_V2" else Decimal(k) / tickets
                    agg[s.name] += p
            byname = {s.name: s for c in kc for s in pools[c]}
            for name, p in sorted(agg.items()):
                s = byname[name]
                if s.vanilla:
                    cands, f = ["--"], None
                else:
                    f = s.min_float + a * (s.max_float - s.min_float)
                    sk = E.Skin(s.name, "Cov", "x", s.min_float, s.max_float)
                    cands = E.boundary_candidates(sk, f, eps)
                vs = [values.get(name, {}).get(w) for w in cands]
                if any(v is None for v in vs):
                    complete = False
                    rows.append({"name": name, "p": p, "float": f, "wears": cands, "value": None})
                    continue
                v = min(vs) * factor
                rows.append({"name": name, "p": p, "float": f, "wears": cands, "value": v})
                ev += p * v
                if v > cost:
                    pp += p
            combos[(fm, pm)] = {"status": "COMPLETE" if complete else "UNKNOWN",
                                "ev_net": (ev - cost) if complete else None,
                                "p_profit": pp if complete else None, "rows": rows}
    if all(c["status"] == "COMPLETE" for c in combos.values()):
        bound = {"status": "COMPLETE", "ev_net": min(c["ev_net"] for c in combos.values())}
    else:
        bound = {"status": "UNKNOWN", "ev_net": None}
    return {"combos": combos, "conservative_bound": bound}


def _screen(groups, pools, fvals, cost: float, factor: float, cache: dict) -> float | None:
    """Fast float estimate (nominal wear), min over the 4 models; None if a needed price is missing."""
    kc: dict[str, int] = defaultdict(int)
    for c, _, k in groups:
        kc[c] += k
    tickets = sum(k * len(pools[c]) for c, k in kc.items())
    best = None
    for fm in E.FLOAT_MODELS:
        a = round(_avg(groups, fm), 9)
        sums = {}
        for c in kc:
            key = (c, a)
            if key not in cache:
                tot = 0.0
                for sp in pools[c]:
                    w = "--" if sp.vanilla else E.wear_of(sp.min_float + a * (sp.max_float - sp.min_float))
                    v = fvals.get(sp.name, {}).get(w)
                    if v is None:
                        tot = None
                        break
                    tot += v
                cache[key] = tot
            if cache[key] is None:
                return None
            sums[c] = cache[key]
        share = sum(k / N_IN * sums[c] / len(pools[c]) for c, k in kc.items())
        pooled = sum(k * sums[c] for c, k in kc.items()) / tickets
        m = min(share, pooled) * factor - cost
        best = m if best is None else min(best, m)
    return best


def scan_knives(catalog, specials, pools_by_col, book, buy_markets, sell_markets, fees, haircut=None,
                stattrak_modes=(False, True), min_listings: int = 1, output_hold_days=None, top_n: int = 100,
                valuation: str = "real"):
    """Exhaustive over single-collection (5x) and two-collection (k + 5-k) contracts per route group.
    Stage 1: fast float screen of every contract (patient exit). Stage 2: exact Decimal evaluation of the best
    3 x top_n in both exits. min_listings defaults to 1 for knives (thin books are normal)."""
    _check_currency(fees, list(buy_markets) + list(sell_markets))
    groups_by_days = route_groups(fees, buy_markets)
    hc = {(d, m): haircut_for(fees, hold_days(fees, d, m, output_hold_days), haircut)
          for d in groups_by_days for m in ("patient", "instant")}
    stage1, n_eval, n_missing = [], 0, 0
    for st in stattrak_modes:
        pools = {c: p for c, p in pools_by_col.items()
                 if p and not (st and any(s.kind == "Gloves" or not s.stattrak for s in p))}
        vals = {}
        for mode in ("patient", "instant"):
            v = {}
            for c, p in pools.items():
                vm = valuation if mode == "patient" else mode
                vv, _ = output_values(p, book, sell_markets, st, Decimal(0), fees, vm, min_listings)
                v.update(vv)
            vals[mode] = v
        fvals = {n: {w: float(x) for w, x in d.items()} for n, d in vals["patient"].items()}
        cache: dict = {}
        for d, ms in groups_by_days.items():
            opts = build_options(catalog, book, ms, st, souvenir=False, fees=fees)
            cols = sorted(c for (c, t) in opts if t == "Cov" and c in pools)
            combos = [[(c, o, N_IN)] for c in cols for o in opts[(c, "Cov")]]
            for a, b in combinations(cols, 2):
                for oa in opts[(a, "Cov")]:
                    for ob in opts[(b, "Cov")]:
                        for k in range(1, N_IN):
                            combos.append([(a, oa, k), (b, ob, N_IN - k)])
            fp = 1.0 - float(hc[(d, "patient")])
            for g in combos:
                cost = sum(o.cost * k for _, o, k in g)
                n_eval += 1
                s1 = _screen(g, pools, fvals, float(cost), fp, cache)
                if s1 is None:
                    n_missing += 1
                    continue
                stage1.append((s1, st, d, g, cost, pools, vals))
    stage1.sort(key=lambda t: -t[0])
    out = []
    for s1, st, d, g, cost, pools, vals in stage1[:3 * top_n]:
        rec = {"stattrak": st, "route_input_days": d, "groups": g, "cost": cost, "stage1": s1,
               "phased_outputs": sorted({s.name for c, _, _ in g for s in pools[c] if s.phased})}
        for mode in ("patient", "instant"):
            r = evaluate_knife(g, pools, vals[mode], cost, factor=1 - hc[(d, mode)])
            rec[mode] = {"bound": r["conservative_bound"]["ev_net"], "status": r["conservative_bound"]["status"],
                         "result": r, "haircut": hc[(d, mode)], "days": hold_days(fees, d, mode, output_hold_days)}
        out.append(rec)
    out.sort(key=lambda r: (r["patient"]["bound"] is None, -(r["patient"]["bound"] or 0)))
    return out[:top_n], {"knife_contracts_evaluated": n_eval, "knife_skipped_missing_price": n_missing,
                         "knife_stage2": min(len(stage1), 3 * top_n), "collections_with_pool": len(pools_by_col)}
