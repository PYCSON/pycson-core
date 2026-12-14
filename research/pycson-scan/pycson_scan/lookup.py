"""Full float map + single-listing check (v0.5, "全量配方图").

The value of an input listing depends on its exact float, which band-floor prices cannot show. This module
enumerates, from the catalog and today's OUTPUT prices only (no input prices needed):

  for every input skin (normal and StatTrak), every average-float target A where some output changes wear
  (the "breakpoints" of its collection), the normalized model (CS2 since 2025-10-23):
      max input float  f_max = skin.min + A * (skin.max - skin.min)
      outputs and their wears at A, expected net output value EV(A) (realistic exit, fees, hold risk)
      value per input = EV(A) / 10, max price for a target ROI = value / (1 + roi)

and then answers, for any listing you see:  "skin, float, price -> worth buying, and for which contract?"

    python3 -m pycson_scan.lookup build --steamdt ~/pycson_prices/snap2,~/pycson_prices/snap2_refresh
    python3 -m pycson_scan.lookup check "XM1014 | 焚烬之鳄" 0.1748 94.79
    python3 -m pycson_scan.lookup check "XM1014 | 焚烬之鳄" 0.1748 94.79 --st

Values assume a contract of 10 inputs from the same collection all at or below f_max (any skins of that
collection and tier); mixing with other collections changes the odds and is handled by floatcraft.py.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

from .catalog import TIERS, WEAR_BANDS, WEAR_NAMES, load_catalog
from .search import haircut_for, hold_days, output_values_real

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MAP = Path.home() / "pycson_prices" / "float_map.json"
ZH = ROOT / "data" / "zh_names.json"


def _wear(x: float) -> str:
    for c, _lo, hi in WEAR_BANDS:
        if x < hi:
            return c
    return "BS"


def breakpoints(pool):
    out = set()
    for o in pool:
        r = o.max_float - o.min_float
        for t in (0.07, 0.15, 0.38, 0.45):
            a = (t - o.min_float) / r - 1e-4
            if 0 < a < 1:
                out.add(round(a, 6))
    out.add(1.0)
    return sorted(out)


def build_map(catalog, book, fees, sell_markets, min_output_listings=3, input_days=7):
    """-> list of rows (dicts), one per (stattrak, input skin, breakpoint A)."""
    idx = catalog.by_collection_tier()
    hp = float(haircut_for(fees, hold_days(fees, input_days, "patient")))
    rows = []
    for st in (False, True):
        for (col, tier), skins in idx.items():
            if tier not in TIERS[:-1]:
                continue
            nxt = TIERS[TIERS.index(tier) + 1]
            pool = [o for o in idx.get((col, nxt), []) if o.stattrak or not st]
            if not pool:
                continue
            vals, _ = output_values_real(pool, book, sell_markets, st, fees, min_output_listings)
            for A in breakpoints(pool):
                ev, outs, ok = 0.0, [], True
                for o in pool:
                    w = _wear(o.min_float + A * (o.max_float - o.min_float))
                    v = vals.get(o.name, {}).get(w)
                    if v is None:
                        ok = False
                        break
                    ev += float(v) * (1 - hp) / len(pool)
                    outs.append([o.name, w, round(float(v), 2)])
                if not ok:
                    continue
                for s in skins:
                    if st and not s.stattrak:
                        continue
                    fmax = s.min_float + A * (s.max_float - s.min_float)
                    rows.append({"st": st, "skin": s.name, "collection": col, "tier": tier, "A": A,
                                 "min_float": s.min_float, "max_float": s.max_float, "fmax": round(fmax, 6),
                                 "band": _wear(min(fmax, s.max_float - 1e-9)), "value": round(ev / 10, 4),
                                 "outputs": outs})
    return rows


def check(rows, skin_query: str, flt: float, price: float, st: bool = False, roi: float = 0.15, zh=None):
    """Best contract value for one listing. Returns (verdict dict, candidate rows sorted by value)."""
    zh = zh or {}
    q = skin_query.strip().lower().replace("（", "(").replace("）", ")")
    names = {r["skin"] for r in rows}
    hit = [n for n in names if n.lower() == q or zh.get(n, "").lower() == q]
    if not hit:
        hit = [n for n in names if q in n.lower() or q in zh.get(n, "").lower()]
    if len(hit) != 1:
        return {"error": "找不到唯一匹配" if not hit else "匹配到多个：" + "；".join(sorted(zh.get(n, n) for n in hit)[:10])}, []
    name = hit[0]
    cands = [r for r in rows if r["skin"] == name and r["st"] == st and flt <= r["fmax"] + 1e-12]
    cands.sort(key=lambda r: -r["value"])
    if not cands:
        return {"error": "这个浮漂没有可用的合同数据（可能产物缺价格）"}, []
    best = cands[0]
    maxp = best["value"] / (1 + roi)
    return {"skin": zh.get(name, name), "st": st, "float": flt, "price": price, "value_per_input": best["value"],
            "max_price_for_roi": round(maxp, 2), "roi_target": roi, "verdict": "值得买" if price <= maxp else "太贵",
            "profit_per_input_at_price": round(best["value"] - price, 2), "contract_float_cap": best["fmax"],
            "collection": best["collection"],
            "outputs": [[zh.get(n, n), WEAR_NAMES[w], v] for n, w, v in best["outputs"]]}, cands


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["build", "check"])
    ap.add_argument("args", nargs="*")
    ap.add_argument("--steamdt", help="snapshot folders, comma-separated (later folders override earlier)")
    ap.add_argument("--map", default=str(DEFAULT_MAP))
    ap.add_argument("--csv", default=None, help="build: also write the full map as CSV (Chinese headers)")
    ap.add_argument("--catalog", default=str(ROOT / "data" / "bymykel_skins_376d8bd.json"))
    ap.add_argument("--fees", default=str(ROOT / "fees.json"))
    ap.add_argument("--sell", default="buff163,youpin,c5game")
    ap.add_argument("--st", action="store_true", help="check: the listing is StatTrak")
    ap.add_argument("--roi", type=float, default=0.15)
    a = ap.parse_args(argv)
    zh = json.loads(ZH.read_text(encoding="utf-8")) if ZH.exists() else {}
    if a.cmd == "build":
        if not a.steamdt:
            sys.exit("build 需要 --steamdt")
        from .steamdt import load_many
        book = load_many([d for d in a.steamdt.split(",") if d.strip()])
        cat = load_catalog(a.catalog)
        fees = json.loads(Path(a.fees).read_text(encoding="utf-8"))
        rows = build_map(cat, book, fees, [m for m in a.sell.split(",") if m])
        out = Path(a.map).expanduser()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps({"source": book.source, "rows": rows}, ensure_ascii=False), encoding="utf-8")
        if a.csv:
            with open(Path(a.csv).expanduser(), "w", newline="", encoding="utf-8-sig") as fh:
                w = csv.writer(fh)
                w.writerow(["StatTrak", "材料", "收藏", "档次", "浮漂上限(含)", "所在磨损档", "每件价值",
                            "回报15%时单件最高价", "产物(炼出磨损:净值)"])
                for r in sorted(rows, key=lambda r: (r["skin"], r["st"], r["fmax"])):
                    w.writerow(["是" if r["st"] else "", zh.get(r["skin"], r["skin"]), r["collection"], r["tier"],
                                r["fmax"], WEAR_NAMES[r["band"]], r["value"], round(r["value"] / 1.15, 2),
                                " / ".join(f"{zh.get(n, n)}({WEAR_NAMES[w]}:{v})" for n, w, v in r["outputs"])])
        print(json.dumps({"rows": len(rows), "map": str(out), "csv": a.csv, "source": book.source}, ensure_ascii=False))
        return
    if len(a.args) != 3:
        sys.exit('用法：check "皮肤名" 浮漂 价格 [--st]')
    rows = json.loads(Path(a.map).expanduser().read_text(encoding="utf-8"))["rows"]
    res, cands = check(rows, a.args[0], float(a.args[1]), float(a.args[2]), a.st, a.roi, zh)
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
