"""Nightly global solve (v0.6): best contracts over ALL offers of each rarity, any number of collections.

    python3 -m pycson_scan.solve --steamdt ~/pycson_prices/snap3,~/pycson_prices/snap3_refresh --out ~/pycson_prices/solve_snap3.csv
    python3 -m pycson_scan.solve --steamdt ... --listings my_listings.csv      # add real listings with exact floats

Expected value uses the realistic exit price and the DRIFT part of the hold model only; price volatility is
reported as separate risk columns (it is a risk, not an expected loss). Band quotes are assumed to sit at the
WORST float of their band, so a "blind" contract works with any listing of that band.

--listings CSV columns: skin (English base name, e.g. "AUG | Fleet Flock"), float, price (cash CNY, all-in),
optional stattrak (1/0), souvenir (1/0), src (c5#ID or csfloat#ID for deduplication, otherwise free text).
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
import time
from decimal import Decimal
from pathlib import Path

from .catalog import TIERS, WEAR_NAMES, load_catalog
from .listings import unique_listings
from .search import hold_days, output_values
from .solver import build_groups, risk_stats

ROOT = Path(__file__).resolve().parent.parent
TIER_ZH = {"Con": "消费级", "Ind": "工业级", "Mil": "军规级", "Res": "受限", "Cla": "保密", "Cov": "隐秘"}
WEAR_ZH = {"FN": "崭新", "MW": "略磨", "FT": "久经", "WW": "破损", "BS": "战痕"}


def read_listings(path) -> list[dict]:
    out = []
    with open(Path(path).expanduser(), encoding="utf-8-sig") as fh:
        for r in csv.DictReader(fh):
            try:
                out.append({"skin": r["skin"].strip(), "float": float(r["float"]), "price": float(r["price"]),
                            "stattrak": str(r.get("stattrak", "")).strip() in ("1", "true", "True", "是"),
                            "souvenir": str(r.get("souvenir", "")).strip() in ("1", "true", "True", "是"),
                            "src": (r.get("src") or "listing").strip()})
            except (KeyError, ValueError):
                continue
    return out


DEFAULT_FILTERS = {
    "min_cost": 30.0, "max_cost": None, "min_profit": 0.0,
    "tiers": None,                 # e.g. ["Res", "Cla"]; None = all (Con, Ind, Mil, Res, Cla)
    "allow_stattrak": True, "allow_normal": True, "allow_souvenir": True,
    "include_collections": None,   # list of collection names (English, as in the catalog); None = all
    "exclude_collections": [],
    "max_collections": None,       # at most this many collections mixed in one contract
    "max_markets": None,           # at most this many buy markets in one contract
    "min_p_win": None,             # e.g. 0.6
    "min_worst": None,             # e.g. -50  (worst outcome minus cost, in CNY)
    "min_score": None,             # expected profit / total standard deviation
    "only_exact": False,           # only contracts built entirely from listings with known floats
}


def load_filters(path=None) -> dict:
    """Only the limits written in the file (checked); everything else keeps the command-line value or the default."""
    if not path:
        return {}
    user = json.loads(Path(path).expanduser().read_text(encoding="utf-8"))
    unknown = set(user) - set(DEFAULT_FILTERS) - {"_comment"}
    if unknown:
        sys.exit("filters 里有不认识的条件：" + "、".join(sorted(unknown)))
    bad = [t for t in (user.get("tiers") or []) if t not in TIERS[:-1]]
    if bad:
        sys.exit(f"filters 的 tiers 只能用 {list(TIERS[:-1])}，不认识：{bad}")
    return {k: v for k, v in user.items() if k != "_comment"}


_W = {}          # shared with forked workers


def _solve_group(i: int):
    g, cfg = _W["groups"][i], _W["cfg"]
    inst = {}
    for _c, pool in g.pools.items():
        v, _ = output_values(pool, _W["book"], _W["sell"], g.stattrak, Decimal(0), _W["fees"], "instant", 1)
        inst.update({k: {w: float(x) for w, x in d.items()} for k, d in v.items()})
    found = {}
    cols = None
    if cfg["include_collections"]:
        cols = set(cfg["include_collections"])
    if cfg["exclude_collections"]:
        cols = (cols or {o.cid for o in g.offers}) - set(cfg["exclude_collections"])
    for h in _W["hurdles"]:
        for c in g.solve(hurdle=h, min_profit=cfg["min_profit"] or 0.0, min_cost=cfg["min_cost"] or 0.0,
                         max_cost=cfg["max_cost"] or 1e18, top=200, collections=cols):
            iv, ok = 0.0, True
            for p, _v, name, w in c.outcomes:
                x = inst.get(name, {}).get(w)
                if x is None:
                    ok = False
                    break
                iv += p * x
            c.instant_profit = (iv - c.cost) if ok else None
            c.risk = risk_stats(c, _W["hm"], _W["days"])
            found.setdefault(c.key(), c)
    return list(found.values())


def _passes(c, cfg) -> bool:
    if cfg["max_collections"] and len({o.cid for o, _ in c.items}) > cfg["max_collections"]:
        return False
    if cfg["max_markets"] and len({o.label.split("@")[-1].split("#")[0] for o, _ in c.items}) > cfg["max_markets"]:
        return False
    if cfg["min_p_win"] is not None and c.p_profit < cfg["min_p_win"]:
        return False
    if cfg["min_worst"] is not None and c.worst < cfg["min_worst"]:
        return False
    if cfg["min_score"] is not None and c.risk["snr"] < cfg["min_score"]:
        return False
    if cfg["only_exact"] and not all(o.exact for o, _ in c.items):
        return False
    return True


def run(catalog, book, buy, sell, fees, valuation="real", listings=None, min_cost=30.0, max_cost=1e18,
        min_profit=0.0, hurdles=(0.0, 0.05, 0.10), min_input_listings=3, per_combo=2, input_days=7,
        depth="ladder", depth_frac=0.10, depth_step=0.15, workers=1, filters=None):
    """filters (dict, see DEFAULT_FILTERS) override min_cost / max_cost / min_profit and restrict the search itself
    (tiers, StatTrak, souvenir, collections), which also cuts the computation."""
    cfg = dict(DEFAULT_FILTERS)
    cfg.update({"min_cost": min_cost, "max_cost": max_cost, "min_profit": min_profit})
    cfg.update(filters or {})
    hm = fees["assumptions"]["hold_model"]
    days = hold_days(fees, input_days, "patient")
    drift = max(0.0, -float(hm["drift_per_day"]) * days)
    sigma = float(hm["vol_per_day"]) * math.sqrt(days)
    modes = tuple(m for m, ok in ((False, cfg["allow_normal"] or cfg["allow_souvenir"]), (True, cfg["allow_stattrak"])) if ok)
    groups = build_groups(catalog, book, buy, sell, fees, valuation=valuation, drift_haircut=drift,
                          min_input_listings=min_input_listings, listings=listings, depth=depth,
                          depth_frac=depth_frac, depth_step=depth_step, souvenir=cfg["allow_souvenir"],
                          tiers=tuple(cfg["tiers"]) if cfg["tiers"] else TIERS[:-1], stattrak_modes=modes)
    if not cfg["allow_normal"]:
        for g in groups:
            if not g.stattrak:
                g.offers = [o for o in g.offers if o.souvenir]
    _W.update(groups=groups, cfg=cfg, book=book, sell=sell, fees=fees, hm=hm, days=days, hurdles=hurdles)
    order = sorted(range(len(groups)), key=lambda i: -len(groups[i].offers))
    if workers > 1 and len(groups) > 1:
        import multiprocessing as mp
        with mp.get_context("fork").Pool(min(workers, len(groups))) as pool:
            parts = pool.map(_solve_group, order, chunksize=1)
    else:
        parts = [_solve_group(i) for i in order]
    found = [c for part in parts for c in part if _passes(c, cfg)]
    # rank by signal-to-noise (expected profit / total standard deviation): the single score that weighs profit
    # against the lottery of outputs and the calibrated price risk; depth is already inside the cost (ladder)
    best = sorted(found, key=lambda c: -c.risk["snr"])
    seen, out = {}, []
    for c in best:
        k = (c.tier, c.stattrak, frozenset(o.cid for o, _ in c.items), any(o.exact for o, _ in c.items))
        seen[k] = seen.get(k, 0) + 1
        if seen[k] <= per_combo:
            out.append(c)
    return out, {"days": days, "drift_haircut": drift, "sigma_hold": sigma, "groups": len(groups),
                 "offers": sum(len(g.offers) for g in groups), "workers": workers}


def to_records(contracts, snapshot: str = "") -> list[dict]:
    """Machine-readable contracts (ledger, watch): every input line and every possible output."""
    recs = []
    for c in contracts:
        recs.append({
            "snapshot": snapshot, "tier": c.tier, "stattrak": c.stattrak, "A": c.A, "profit": round(c.profit, 2),
            "cost": round(c.cost, 2), "value": round(c.value, 2), "roi": round(c.roi, 4),
            "p_win": round(c.p_profit, 3), "worst": round(c.worst, 2), "score": round(c.risk["snr"], 3),
            "exact": all(o.exact for o, _ in c.items), "est_units": sum(k for o, k in c.items if o.est),
            "items": [{"skin": o.skin, "band": o.label.replace("纪念品 ", "")[:2] if not o.exact else None,
                       "souvenir": o.souvenir, "float": round(o.flt, 6), "price": round(o.price, 2), "qty": k,
                       "src": o.label, "exact": o.exact, "est": o.est} for o, k in c.items],
            "outcomes": [{"p": round(p, 5), "value": round(v, 2), "skin": n, "wear": w} for p, v, n, w in c.outcomes]})
    return recs


def data_time(dirs) -> int:
    """When the newest of these snapshots finished (DONE.txt holds 'YYYY-mm-dd HH:MM:SS'); now if unknown."""
    best = 0
    for d in dirs:
        f = Path(d.strip()).expanduser() / "DONE.txt"
        try:
            best = max(best, int(time.mktime(time.strptime(f.read_text().strip()[:19], "%Y-%m-%d %H:%M:%S"))))
        except (OSError, ValueError):
            continue
    return best or int(time.time())


def family_of(rec: dict) -> str:
    main = max(rec["items"], key=lambda it: it["qty"])
    return ("ST " if rec["stattrak"] else "") + ("纪念品 " if main["souvenir"] else "") + main["skin"]


def write_buylist(path, contracts, zh, top: int = 20):
    """One line per unit to buy, for the best contracts: what, where, at which float, up to which price."""
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["合同", "评分", "期望利润", "成本", "序号", "材料", "StatTrak", "纪念品", "磨损", "单价", "来源/挂单号",
                    "备注"])
        for i, c in enumerate(contracts[:top], 1):
            j = 0
            for o, k in sorted(c.items, key=lambda t: (t[0].skin, t[0].flt)):
                for _ in range(k):
                    j += 1
                    note = "估计价，需核对" if o.est else ("指定这一件" if o.exact else "该档任意一件，磨损不限")
                    w.writerow([i, f"{c.risk['snr']:.3f}", f"{c.profit:.2f}", f"{c.cost:.2f}", j, zh.get(o.skin, o.skin),
                                "是" if c.stattrak else "", "是" if o.souvenir else "",
                                f"{o.flt:.6f}" if o.exact else f"≤ {o.flt:.2f}", f"{o.price:.2f}", o.label, note])


def write_csv(path, contracts, zh, info):
    def nm(x):
        return zh.get(x, x)
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["排名", "档次", "StatTrak", "评分（期望利润÷总波动）", "每100元每天期望收益", "能否下单", "期望利润", "成本",
                    "回报率", "保本平均买价", "下单前要核对",
                    "若10件都按最低价的利润（乐观）", "赚钱概率", "最坏结果", "最好结果",
                    "价格跌1个标准差后的期望利润", "立刻卖给求购的期望利润", "是否需要挑浮漂", "材料（件数 x 名称 [来源 单价]）",
                    "产物（概率 名称 磨损 到手价）", "平均位置上限A", "实际平均位置", "item_names"])
        for i, c in enumerate(contracts, 1):
            best = max(v for _, v, *_ in c.outcomes) - c.cost
            sig = c.risk["profit_minus_1sd_price"]
            mats = " + ".join(f"{k}x {nm(o.skin)} [{o.label} ¥{o.price:.2f}]" for o, k in
                              sorted(c.items, key=lambda t: -t[1]))
            outs = " / ".join(f"{p * 100:.0f}% {nm(n)} {WEAR_ZH[wr]} ¥{v:.0f}" for p, v, n, wr in
                              sorted(c.outcomes, key=lambda t: -t[0]))
            names = set()
            for o, _k in c.items:
                band = o.label.replace("纪念品 ", "")[:2]
                if band in WEAR_NAMES:
                    names.add(("StatTrak™ " if c.stattrak else ("Souvenir " if o.souvenir else "")) + f"{o.skin} ({WEAR_NAMES[band]})")
            for _p, _v, n, wr in c.outcomes:
                names.add(("StatTrak™ " if c.stattrak else "") + f"{n} ({WEAR_NAMES[wr]})")
            n_items = sum(k for _, k in c.items)
            n_est = sum(k for o, k in c.items if o.est)
            optimistic = c.value - sum(o.floor * k if not o.exact else o.price * k for o, k in c.items)
            if n_est:
                status = f"待核对：{n_est} 件是估计价"
            else:
                status = "报价内可买齐" if not any(o.exact for o, _ in c.items) else "按清单买"
            need = {}
            for o, k in c.items:
                if not o.exact:
                    key = (nm(o.skin), o.label.replace("估计第二档", "").rstrip("@").split("@")[0])
                    need[key] = need.get(key, 0) + k
            check = "；".join(f"{a} {b}：最便宜的 {k} 件" for (a, b), k in need.items())
            w.writerow([i, TIER_ZH.get(c.tier, c.tier), "是" if c.stattrak else "", f"{c.risk['snr']:.3f}",
                        f"{c.risk['daily_return_pct']:.3f}", status, f"{c.profit:.2f}",
                        f"{c.cost:.2f}", f"{c.roi * 100:.1f}%", f"{c.value / n_items:.2f}", check, f"{optimistic:.2f}",
                        f"{c.p_profit * 100:.0f}%", f"{c.worst:.2f}", f"{best:.2f}", f"{sig:.2f}",
                        "" if c.instant_profit is None else f"{c.instant_profit:.2f}",
                        "要（含指定浮漂的挂单）" if any(o.exact for o, _ in c.items) else "不用（该档任意浮漂）",
                        mats, outs, f"{c.A:.4f}", f"{c.a_sum / sum(k for _, k in c.items):.4f}", ";".join(sorted(names))])


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--steamdt", required=True, help="snapshot folders, comma-separated")
    ap.add_argument("--out", default="solve.csv")
    ap.add_argument("--listings", default=None)
    ap.add_argument("--catalog", default=str(ROOT / "data" / "bymykel_skins_376d8bd.json"))
    ap.add_argument("--fees", default=str(ROOT / "fees.json"))
    ap.add_argument("--buy", default="buff163,youpin,c5game")
    ap.add_argument("--sell", default="buff163,youpin,c5game")
    ap.add_argument("--valuation", choices=["real", "ask"], default="real")
    ap.add_argument("--min-cost", type=float, default=30.0)
    ap.add_argument("--max-cost", type=float, default=1e18)
    ap.add_argument("--min-profit", type=float, default=0.0)
    ap.add_argument("--min-input-listings", type=int, default=3)
    ap.add_argument("--depth", choices=["ladder", "floor"], default="ladder",
                    help="ladder: only ~10%% of a market's listings are assumed to cost the quoted price")
    ap.add_argument("--depth-frac", type=float, default=0.10)
    ap.add_argument("--depth-step", type=float, default=0.15)
    ap.add_argument("--workers", type=int, default=4, help="rarity groups solved in parallel")
    ap.add_argument("--filters", default=None, help="JSON file with your own limits (see filters_example.json)")
    ap.add_argument("--listings-dir", default=None, help="folder written by pycson_scan.listings collect")
    ap.add_argument("--listings-max-age-hours", type=float, default=24.0)
    ap.add_argument("--json", default=None, help="also write machine-readable contracts (for the ledger)")
    ap.add_argument("--buylist", default=None, help="also write a unit-by-unit buy list of the best contracts")
    a = ap.parse_args(argv)
    from .steamdt import load_many
    book = load_many([d for d in a.steamdt.split(",") if d.strip()])
    cat = load_catalog(a.catalog)
    fees = json.loads(Path(a.fees).read_text(encoding="utf-8"))
    zh_p = ROOT / "data" / "zh_names.json"
    zh = json.loads(zh_p.read_text(encoding="utf-8")) if zh_p.exists() else {}
    listings = read_listings(a.listings) if a.listings else []
    if a.listings_dir:
        from .listings import load as load_listings
        listings += load_listings(Path(a.listings_dir).expanduser(), a.listings_max_age_hours * 3600)
    listings = unique_listings(listings)
    res, info = run(cat, book, [m for m in a.buy.split(",") if m], [m for m in a.sell.split(",") if m], fees,
                    valuation=a.valuation, listings=listings or None,
                    min_cost=a.min_cost, max_cost=a.max_cost, min_profit=a.min_profit,
                    min_input_listings=a.min_input_listings, depth=a.depth, depth_frac=a.depth_frac,
                    depth_step=a.depth_step, workers=a.workers, filters=load_filters(a.filters) if a.filters else None)
    info["listings"] = len(listings)
    out = Path(a.out).expanduser()
    write_csv(out, res, zh, info)
    if a.json:
        Path(a.json).expanduser().write_text(json.dumps({"source": book.source, "created": int(time.time()),
                                                          "data_time": data_time(a.steamdt.split(",")),
                                                          "contracts": to_records(res, book.source)},
                                                         ensure_ascii=False), encoding="utf-8")
    if a.buylist:
        write_buylist(Path(a.buylist).expanduser(), res, zh)
    print(json.dumps({"contracts": len(res), "profit_ge_20": sum(c.profit >= 20 for c in res),
                      "roi_ge_5pct_cost_ge_50": sum(c.roi >= 0.05 and c.cost >= 50 for c in res),
                      "all_outcomes_win": sum(c.worst > 0 for c in res),
                      "built_from_exact_listings": sum(all(o.exact for o, _ in c.items) for c in res),
                      "no_estimated_prices": sum(not any(o.est for o, _ in c.items) for c in res), "out": str(out), "source": book.source,
                      **info}, ensure_ascii=False))


if __name__ == "__main__":
    main()
