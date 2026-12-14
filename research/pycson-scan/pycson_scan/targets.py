"""Target list for listing-level data (v0.7): which items are worth pulling individual listings for.

Listing queries are the scarce resource, so they go where exact floats can matter most:
  1. "float upside": contracts that become profitable IF floats at the best end of each wear band could be bought
     at the band's cheapest price. That is an upper bound (nobody sells every float at the floor), so it does not
     say a contract exists - it says where a mispriced low-float listing would be worth the most;
  2. "near break-even": the best blind contracts of the nightly solve, where real depth decides.
For every target the CSV gives the float cap that the contract needs for that skin and the highest price per
unit that still leaves the contract at break-even, so a listing can be judged on sight.

    python3 -m pycson_scan.targets --steamdt ~/pycson_prices/snap4,~/pycson_prices/snap4_refresh --out ~/pycson_prices/targets.csv
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

from .catalog import WEAR_BANDS, WEAR_NAMES, load_catalog
from .solver import Offer, build_groups, pool_breakpoints, risk_stats, wear_at

WEAR_ZH = {"FN": "崭新", "MW": "略磨", "FT": "久经", "WW": "破损", "BS": "战痕"}

ROOT = Path(__file__).resolve().parent.parent


def build(catalog, book, buy, sell, fees, n_names: int = 300, min_cost: float = 30.0, per_collection: int = 2):
    hm = fees["assumptions"]["hold_model"]
    by_name = {s.name: s for s in catalog.skins}
    rows, seen = [], {}
    for why, kw in (("浮漂上限", dict(float_assumption="best", depth="floor")), ("接近保本", dict())):
        cands = []
        for g in build_groups(catalog, book, buy, sell, fees, min_input_listings=3, **kw):
            for col in sorted({o.cid for o in g.offers}):
                for c in g.solve(min_profit=-1e9 if why == "接近保本" else 0.0, min_cost=min_cost, top=per_collection,
                                 collections={col}):
                    cands.append((risk_stats(c, hm, 10)["snr"], c))
            for c in g.solve(min_profit=0.0, min_cost=min_cost, top=30):
                cands.append((risk_stats(c, hm, 10)["snr"], c))
        cands.sort(key=lambda t: -t[0])
        for snr, c in cands:
            if why == "接近保本" and c.roi < -0.10:
                continue
            n_items = sum(k for _, k in c.items)
            for o, k in c.items:
                band = o.label.replace("纪念品 ", "")[:2]
                if band not in WEAR_NAMES:
                    continue
                s = by_name[o.skin]
                mhn = s.market_hash_name(band, stattrak=c.stattrak, souvenir=o.souvenir)
                if mhn in seen:
                    continue
                seen[mhn] = True
                rows.append({"market_hash_name": mhn, "why": why, "skin": o.skin, "band": band,
                             "stattrak": c.stattrak, "souvenir": o.souvenir, "floor": round(o.floor or o.price, 2),
                             "contract_A": round(c.A, 4),
                             "float_cap": round(s.min_float + c.A * (s.max_float - s.min_float), 5),
                             "breakeven_price": round(c.value / n_items, 2), "contract_profit": round(c.profit, 2),
                             "contract_cost": round(c.cost, 2), "score": round(snr, 3), "tier": c.tier})
            if len(rows) >= n_names and why == "浮漂上限":
                break
        n_names += 150            # the near-break-even pass may add up to 150 more names
    return rows


def checklist(catalog, book, buy, sell, fees, top: int = 30, min_cost: float = 30.0, min_headroom: float = 0.10,
              depth_frac: float = 0.10, depth_step: float = 0.15, per_skin: int = 1) -> list[dict]:
    """The by-hand test of the float hypothesis: single-item contracts where a float limit INSIDE a wear band
    lifts the outputs to a better wear.

    For input skin X and a breakpoint A of its collection, ten X with float <= cap = min + A * (max - min) give
    outputs worth `slot` per input (expected, realistic exit). The band's cheapest listing costs `floor`.
    headroom = slot / floor - 1 is how much more than the floor a qualifying listing may cost before the contract
    stops paying. Whether qualifying listings really sell near the floor is exactly what band prices cannot show:
    open the item on BUFF, set the float filter to <= cap, and read the 10th cheapest price.

    share = part of the band that qualifies (if floats were spread evenly); reach = how deep in the price list
    the 10th qualifying listing would then sit; est_profit prices that depth with the ladder used by the solver
    (depth_frac of the listings at the floor, +depth_step per further depth_frac). A guess to rank by, no more."""
    idx = catalog.by_collection_tier()
    pl = fees.get("platforms", {})
    mult = {m: (1 + float(pl.get(m, {}).get("buyer_fee", "0"))) * float(pl.get(m, {}).get("cash_per_price_unit", "1"))
            for m in buy}
    band = {c: (lo, hi) for c, lo, hi in WEAR_BANDS}
    rows = []
    for g in build_groups(catalog, book, buy, sell, fees, min_input_listings=3, depth="floor"):
        for col, pool in g.pools.items():
            for s in idx.get((col, g.tier), []):
                if g.stattrak and not s.stattrak:
                    continue
                rng = s.max_float - s.min_float
                for A in pool_breakpoints(pool):
                    slot = g.v(col, A)
                    if slot is None or A >= 1.0:
                        continue
                    cap = s.min_float + A * rng
                    w = wear_at(cap)
                    lo, hi = max(band[w][0], s.min_float), min(band[w][1], s.max_float)
                    if hi <= lo or cap <= lo:
                        continue
                    share = (cap - lo) / (hi - lo)
                    if share > 0.97:                       # (nearly) the whole band qualifies: a blind contract
                        continue
                    for souv in ((False, True) if (s.souvenir and not g.stattrak) else (False,)):
                        mhn = s.market_hash_name(w, stattrak=g.stattrak, souvenir=souv)
                        q = sorted((float(p) * mult[m], m, book.sell_count(mhn, m) or 0) for m in buy
                                   if (p := book.ask(mhn, m)) is not None)
                        if not q or q[0][2] < 3:
                            continue
                        floor, market, _ = q[0]
                        count = sum(c for _p, _m, c in q)
                        headroom = slot / floor - 1
                        if headroom < min_headroom or 10 * floor < min_cost:
                            continue
                        reach = 10 / share
                        enough = count * share >= 10
                        prem = depth_step * int((reach / max(count, 1)) / depth_frac)
                        est = 10 * (slot - floor * (1 + prem))
                        outs = g.outcomes([(Offer(col, s.name, 0.0, floor, 10, ""), 10)], A)
                        rows.append({"market_hash_name": mhn, "skin": s.name, "stattrak": g.stattrak, "souvenir": souv,
                                     "tier": g.tier, "band": w, "float_cap": round(cap, 4), "floor": round(floor, 2),
                                     "market": market, "count": count, "slot": round(slot, 2),
                                     "headroom": round(headroom, 3), "share": round(share, 3),
                                     "reach": int(math.ceil(reach)), "enough": enough, "est_profit": round(est, 1),
                                     "cost_at_floor": round(10 * floor, 1),
                                     "p_win": round(sum(p for p, v, _n, _w in outs if v > floor * 10), 3),
                                     "outs": sorted(outs, key=lambda o: -o[0])})
    # rank: listings must plausibly exist; then by the ladder-priced estimate
    rows = [r for r in rows if r["enough"] and r["est_profit"] > 0]
    rows.sort(key=lambda r: -r["est_profit"] * min(1.0, r["p_win"] + 0.2))
    # Three blocks, so that a by-hand check does not only look at the famous recipes (the likeliest to be priced in):
    #   热门 = best overall; 冷门 = StatTrak / souvenir or few listings; 小额 = ten units cost at most 150 at the floor
    def block(r):
        if r["stattrak"] or r["souvenir"] or r["count"] < 150:
            return "冷门"
        return "小额" if r["cost_at_floor"] <= 150 else "热门"
    quota = {"热门": top - 2 * (top // 3), "冷门": top // 3, "小额": top // 3}
    out, seen, used = [], {}, {k: 0 for k in quota}
    for r in rows:
        k = (r["skin"], r["stattrak"], r["souvenir"])
        b = block(r)
        if seen.get(k, 0) >= per_skin or used[b] >= quota[b]:
            continue
        seen[k] = seen.get(k, 0) + 1
        used[b] += 1
        out.append(dict(r, block=b))
        if len(out) >= top:
            break
    order = {"冷门": 0, "小额": 1, "热门": 2}
    return sorted(out, key=lambda r: order[r["block"]])


def write_checklist(path, rows, zh):
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["序号", "分组", "材料", "类型", "档位", "在平台把磨损筛到 ≤", "该档最低价", "最低价在哪家", "三家在售合计",
                    "保本单价（第10件合格品不高于它就不亏）", "余量（保本÷最低价-1）", "档内合格比例（若磨损均匀）",
                    "大约要翻到第几件", "估算利润（若磨损没被加价）", "按最低价的成本", "赚钱概率", "产物（概率 名称 磨损 到手价）",
                    "你看到的第10件合格品价格（请填）", "market_hash_name"])
        for i, r in enumerate(rows, 1):
            kind = "StatTrak" if r["stattrak"] else ("纪念品" if r["souvenir"] else "普通")
            outs = "；".join(f"{p * 100:.0f}% {zh.get(n, n)} {wr} {v:.0f}" for p, v, n, wr in r["outs"][:6])
            w.writerow([i, r.get("block", ""), zh.get(r["skin"], r["skin"]), kind, WEAR_ZH.get(r["band"], r["band"]),
                        f"{r['float_cap']:.4f}",
                        r["floor"], r["market"], r["count"], r["slot"], f"{r['headroom'] * 100:.0f}%",
                        f"{r['share'] * 100:.0f}%", r["reach"], r["est_profit"], r["cost_at_floor"],
                        f"{r['p_win'] * 100:.0f}%", outs, "", r["market_hash_name"]])


def write_csv(path, rows, zh):
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["market_hash_name", "中文名", "入选原因", "StatTrak", "纪念品", "档位", "档位最低价", "合同要求的磨损上限",
                    "保本单价", "这类合同的利润（上限或现值）", "合同成本", "评分", "档次"])
        for r in rows:
            w.writerow([r["market_hash_name"], zh.get(r["skin"], r["skin"]), r["why"], "是" if r["stattrak"] else "",
                        "是" if r["souvenir"] else "", r["band"], r["floor"], r["float_cap"], r["breakeven_price"],
                        r["contract_profit"], r["contract_cost"], r["score"], r["tier"]])


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--steamdt", required=True)
    ap.add_argument("--out", default="targets.csv")
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--checklist", default=None, help="also write the by-hand float checklist (CSV)")
    ap.add_argument("--checklist-top", type=int, default=30)
    ap.add_argument("--only-checklist", action="store_true")
    ap.add_argument("--catalog", default=str(ROOT / "data" / "bymykel_skins_376d8bd.json"))
    ap.add_argument("--fees", default=str(ROOT / "fees.json"))
    ap.add_argument("--buy", default="buff163,youpin,c5game")
    ap.add_argument("--sell", default="buff163,youpin,c5game")
    a = ap.parse_args(argv)
    from .steamdt import load_many
    book = load_many([d for d in a.steamdt.split(",") if d.strip()])
    cat = load_catalog(a.catalog)
    fees = json.loads(Path(a.fees).read_text(encoding="utf-8"))
    zh_p = ROOT / "data" / "zh_names.json"
    zh = json.loads(zh_p.read_text(encoding="utf-8")) if zh_p.exists() else {}
    buy, sell = [m for m in a.buy.split(",") if m], [m for m in a.sell.split(",") if m]
    res = {}
    if a.checklist:
        ck = checklist(cat, book, buy, sell, fees, top=a.checklist_top)
        write_checklist(Path(a.checklist).expanduser(), ck, zh)
        res.update(checklist=len(ck), checklist_out=str(Path(a.checklist).expanduser()))
    if not a.only_checklist:
        rows = build(cat, book, buy, sell, fees, a.n)
        out = Path(a.out).expanduser()
        write_csv(out, rows, zh)
        res.update(targets=len(rows), float_upside=sum(r["why"] == "浮漂上限" for r in rows),
                   near_breakeven=sum(r["why"] == "接近保本" for r in rows), out=str(out))
    print(json.dumps(res, ensure_ascii=False))

if __name__ == "__main__":
    main()
