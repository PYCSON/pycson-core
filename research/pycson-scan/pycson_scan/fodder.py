"""Fodder market table (v0.7.1): what do listings with a QUALIFYING float really cost, threshold by threshold?

    python3 -m pycson_scan.fodder --steamdt SNAP,SNAP_refresh --listings-dir ~/pycson_prices/listings_c5 \\
        --out ~/pycson_prices/fodder.csv

Background (measured by hand on BUFF, 2026-11-29): float thresholds are priced. The cheapest listing BELOW a
trade-up threshold asks about 1.2x the contract value per input computed here (four items, normal and StatTrak),
while listings just above the threshold sell at the band floor. So buying qualifying inputs at the market price
and trading up loses money; what can pay is the exception. This table finds the exceptions in every item for
which individual listings were fetched:

  炼   qualifying listings that cost LESS than the contract value per input (slot): trading up with them pays;
  捡漏 the cheapest qualifying listing is far below the next qualifying ones: it is under the fodder market;
  比值 cheapest qualifying ask / slot: how the market prices this threshold (about 1.2 = normal, below 1 = cheap).

For input skin X and breakpoint A of its collection: cap = min + A * (max - min); a listing qualifies if its
float <= cap; slot = expected realistic value of the outputs per input when the average position is A.
Reads files only. No buying.
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
from pathlib import Path

from .catalog import WEAR_BANDS, load_catalog
from .listings import unique_listings
from .solver import build_groups, pool_breakpoints, wear_at

ROOT = Path(__file__).resolve().parent.parent
WEAR_ZH = {"FN": "崭新", "MW": "略磨", "FT": "久经", "WW": "破损", "BS": "战痕"}


def table(catalog, book, buy, sell, fees, listings: list[dict], sell_fee: float | None = None) -> list[dict]:
    if sell_fee is None:
        sell_fee = float(fees.get("platforms", {}).get("buff163", {}).get("seller_fee", "0.025"))
    by = {}
    for L in unique_listings(listings):
        by.setdefault((L["skin"], bool(L.get("stattrak")), bool(L.get("souvenir"))), []).append(L)
    idx = catalog.by_collection_tier()
    band = {c: (lo, hi) for c, lo, hi in WEAR_BANDS}
    rows = []
    for g in build_groups(catalog, book, buy, sell, fees, min_input_listings=1, depth="floor"):
        for col, pool in g.pools.items():
            bps = [A for A in pool_breakpoints(pool) if A < 1.0]
            for s in idx.get((col, g.tier), []):
                if g.stattrak and not s.stattrak:
                    continue
                for souv in ((False, True) if not g.stattrak else (False,)):
                    ls = by.get((s.name, g.stattrak, souv))
                    if not ls:
                        continue
                    rng = s.max_float - s.min_float
                    for A in bps:
                        slot = g.v(col, A)
                        if slot is None or slot <= 0:
                            continue
                        cap = s.min_float + A * rng
                        w = wear_at(cap)
                        lo, hi = max(band[w][0], s.min_float), min(band[w][1], s.max_float)
                        if hi <= lo or cap <= lo or (cap - lo) / (hi - lo) > 0.97:
                            continue                       # the threshold is not inside this band
                        inband = sorted((L for L in ls if lo <= L["float"] <= hi), key=lambda L: L["price"])
                        if not inband:
                            continue
                        q = [L for L in inband if L["float"] <= cap]
                        near_hi = min(hi, cap + 0.5 * (cap - lo))
                        above = [L for L in inband if cap < L["float"] <= near_hi]
                        r = {"market_hash_name": s.market_hash_name(w, stattrak=g.stattrak, souvenir=souv),
                             "skin": s.name, "stattrak": g.stattrak, "souvenir": souv, "tier": g.tier, "band": w,
                             "cap": round(cap, 4), "share": round((cap - lo) / (hi - lo), 3), "slot": round(slot, 2),
                             "n_band": len(inband), "n_q": len(q), "floor": inband[0]["price"],
                             "q1": None, "q1_float": None, "q1_src": None, "q3": None, "q10": None, "ratio": None,
                             "below_n": 0, "below_gain": 0.0, "ten": None, "gap": None,
                             "above_n": len(above), "above_min": above[0]["price"] if above else None}
                        if q:
                            r.update(q1=q[0]["price"], q1_float=round(q[0]["float"], 6), q1_src=q[0].get("src"),
                                     ratio=round(q[0]["price"] / slot, 3))
                            cheap = [L for L in q[:10] if L["price"] < slot]
                            r.update(below_n=len(cheap), below_gain=round(sum(slot - L["price"] for L in cheap), 2))
                            if len(q) >= 3:
                                r.update(q3=q[2]["price"], gap=round(q[2]["price"] * (1 - sell_fee) - q[0]["price"], 2))
                            if len(q) >= 10:
                                r.update(q10=q[9]["price"], ten=round(10 * slot - sum(L["price"] for L in q[:10]), 2))
                        rows.append(r)
    rows.sort(key=lambda r: (-(r["ten"] if r["ten"] is not None else -1e9), -r["below_gain"], r["ratio"] or 9e9))
    return rows


def summary(rows: list[dict]) -> dict:
    have = [r for r in rows if r["n_q"]]
    ratios = [r["ratio"] for r in have]
    return {"thresholds": len(rows), "with_qualifying_listings": len(have),
            "median_ratio_cheapest_qualifying_to_value": round(statistics.median(ratios), 3) if ratios else None,
            "cheapest_qualifying_below_value": sum(r["ratio"] < 1 for r in have),
            "ten_qualifying_cost_less_than_value": sum((r["ten"] or 0) > 0 for r in have),
            "profit_of_those_contracts": round(sum(r["ten"] for r in have if (r["ten"] or 0) > 0), 2),
            "cheapest_30pct_below_third": sum(r["gap"] is not None and r["q1"] <= 0.7 * r["q3"] for r in have)}


def write_csv(path, rows, zh):
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["材料", "类型", "档位", "磨损门槛 ≤", "拉到的该档挂单数", "其中合格", "该档最低价", "合格品最低价",
                    "合格品第3低价", "合格品第10低价", "合同价值÷10（保本单价）", "比值（合格最低÷保本）",
                    "低于保本的合格品件数（前10件内）", "这几件的利润合计", "10件合格品全买的利润",
                    "捡漏差价（第3低价扣费-最低价）", "最便宜合格品的磨损", "来源/挂单号", "门槛上方紧邻的件数",
                    "门槛上方紧邻的最低价", "market_hash_name"])
        for r in rows:
            kind = "StatTrak" if r["stattrak"] else ("纪念品" if r["souvenir"] else "普通")
            f = lambda x: "" if x is None else x
            w.writerow([zh.get(r["skin"], r["skin"]), kind, WEAR_ZH.get(r["band"], r["band"]), f"{r['cap']:.4f}",
                        r["n_band"], r["n_q"], r["floor"], f(r["q1"]), f(r["q3"]), f(r["q10"]), r["slot"], f(r["ratio"]),
                        r["below_n"], r["below_gain"], f(r["ten"]), f(r["gap"]), f(r["q1_float"]), f(r["q1_src"]),
                        r["above_n"], f(r["above_min"]), r["market_hash_name"]])


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--steamdt", required=True)
    ap.add_argument("--listings-dir", required=True)
    ap.add_argument("--listings-max-age-hours", type=float, default=48.0)
    ap.add_argument("--out", required=True)
    ap.add_argument("--catalog", default=str(ROOT / "data" / "bymykel_skins_376d8bd.json"))
    ap.add_argument("--fees", default=str(ROOT / "fees.json"))
    ap.add_argument("--buy", default="buff163,youpin,c5game")
    ap.add_argument("--sell", default="buff163,youpin,c5game")
    a = ap.parse_args(argv)
    from .listings import load as load_listings
    from .steamdt import load_many
    cat = load_catalog(a.catalog)
    fees = json.loads(Path(a.fees).read_text(encoding="utf-8"))
    book = load_many([d for d in a.steamdt.split(",") if d.strip()])
    ls = load_listings(Path(a.listings_dir).expanduser(), a.listings_max_age_hours * 3600)
    rows = table(cat, book, a.buy.split(","), a.sell.split(","), fees, ls)
    zh_p = ROOT / "data" / "zh_names.json"
    zh = json.loads(zh_p.read_text(encoding="utf-8")) if zh_p.exists() else {}
    out = Path(a.out).expanduser()
    write_csv(out, rows, zh)
    print(json.dumps({"listings": len(ls), **summary(rows), "out": str(out)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
