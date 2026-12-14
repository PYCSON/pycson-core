"""Usage:
  python3 -m pycson_scan.cli --mock                                  # synthetic prices, pipeline test only
  python3 -m pycson_scan.cli --steamdt ~/pycson_prices/steamdt_<date>   # SteamDT collector output folder
  python3 -m pycson_scan.cli --prices prices.json                   # saved CSPriceAPI /v1/prices/latest file
Options: --buy buff163,youpin,c5game[,steam_cny] --sell buff163,youpin,c5game --min-listings 3 --top 300
         --output-hold-days N (override) --wallet-ratio 0.80 --haircut 0.05 (fixed; default = day-based hold model)
         --out results.csv --no-stattrak --no-souvenir --no-consumer
All money columns are CNY cash after buyer fee, seller fee, withdrawal fee and the hold haircut.
steam_cny = buy inputs on the Steam Market with wallet money (usable in a trade-up at once); its cash cost is
price x wallet ratio (cash paid per 1 CNY of wallet).
"""
from __future__ import annotations

import argparse
import csv
import json
import time
from decimal import Decimal
from pathlib import Path

from . import engine as E
from .catalog import load_catalog
from .prices import load_cspriceapi_latest, mock_pricebook
from .search import DEFAULT_TIERS, scan

ROOT = Path(__file__).resolve().parent.parent
Q = Decimal("0.01")


def recipe(groups) -> str:
    return " + ".join(f"{k}x {'Souvenir ' if o.souvenir else ''}{o.skin.name} ({o.wear}, f<={o.rep_float:.4f}, "
                      f"{o.price} @{o.market})" for _, o, k in groups)


def item_names_normal(r, idx) -> str:
    """market_hash_names of the inputs and of every possible output (all wears) of a TEN_TO_ONE result row."""
    from .catalog import TIERS
    st = r["stattrak"]
    nxt = TIERS[TIERS.index(r["tier"]) + 1]
    out = {o.skin.market_hash_name(o.wear, st, souvenir=o.souvenir) for _, o, _ in r["groups"]}
    for c in {c for c, _, _ in r["groups"]}:
        for s in idx.get((c, nxt), []):
            if s.stattrak or not st:
                out.update(s.market_hash_name(w, st) for w in s.wears())
    return ";".join(sorted(out))


def item_names_knife(r, pools) -> str:
    st = r["stattrak"]
    out = {o.skin.market_hash_name(o.wear, st) for _, o, _ in r["groups"]}
    for c in {c for c, _, _ in r["groups"]}:
        for s in pools.get(c, []):
            out.update(s.market_hash_name(w, st) for w in s.wears())
    return ";".join(sorted(out))


def _q(x):
    return "" if x is None else str(x.quantize(Q))


def main(argv=None):
    ap = argparse.ArgumentParser()
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--mock", action="store_true")
    src.add_argument("--prices")
    src.add_argument("--steamdt")
    ap.add_argument("--catalog", default=str(ROOT / "data" / "bymykel_skins_376d8bd.json"))
    ap.add_argument("--fees", default=str(ROOT / "fees.json"))
    ap.add_argument("--buy", default="buff163")
    ap.add_argument("--sell", default="buff163")
    ap.add_argument("--haircut", default=None, help="fixed haircut for every route; default: day-based hold model")
    ap.add_argument("--output-hold-days", type=int, default=None, help="override output hold for all routes (default per route: 0 after trading-site inputs, 7 after Steam-Market inputs)")
    ap.add_argument("--wallet-ratio", default=None, help="cash CNY paid per 1 CNY Steam Wallet (steam_cny route)")
    ap.add_argument("--hold-model", default=None, help="JSON from `python3 -m pycson_scan.calibrate` (uses its suggestion)")
    ap.add_argument("--knives", action="store_true", help="also scan 5-Covert -> knife/glove contracts (<out>_knives.csv)")
    ap.add_argument("--min-listings", type=int, default=3)
    ap.add_argument("--valuation", choices=["real", "ask"], default="real",
                    help="exit value of outputs: real = capped by genuine buy orders (default); ask = best listing (v0.4.3)")
    ap.add_argument("--top", type=int, default=300)
    ap.add_argument("--out", default="results.csv")
    ap.add_argument("--no-stattrak", action="store_true")
    ap.add_argument("--no-souvenir", action="store_true", help="do not use Souvenir listings as inputs")
    ap.add_argument("--no-consumer", action="store_true", help="skip Consumer->Industrial contracts")
    ap.add_argument("--include-consumer", action="store_true", help=argparse.SUPPRESS)  # v0.4 flag, now the default
    a = ap.parse_args(argv)
    t0 = time.time()
    buy = [m.strip() for m in a.buy.split(",") if m.strip()]
    sell = [m.strip() for m in a.sell.split(",") if m.strip()]
    cat = load_catalog(a.catalog)
    fees = json.loads(Path(a.fees).read_text(encoding="utf-8"))
    haircut = Decimal(a.haircut) if a.haircut is not None else None
    if a.hold_model:
        sug = json.loads(Path(a.hold_model).expanduser().read_text(encoding="utf-8"))["suggested_hold_model"]
        fees["assumptions"]["hold_model"].update({"drift_per_day": sug["drift_per_day"], "vol_per_day": sug["vol_per_day"],
                                                  "drift_status": sug["source"], "vol_status": sug["source"]})
    if a.wallet_ratio is not None:
        fees["platforms"]["steam_cny"]["cash_per_price_unit"] = a.wallet_ratio
    if a.mock:
        sp_mock = None
        if a.knives:
            from .knife import load_specials
            sp_mock = load_specials(a.catalog)
        book = mock_pricebook(cat, markets=tuple(dict.fromkeys(buy + sell)), specials=sp_mock)
    elif a.steamdt:
        from .steamdt import load_many
        book = load_many([d for d in a.steamdt.split(",") if d.strip()])
    else:
        book = load_cspriceapi_latest(a.prices)
    if not book.prices:
        head = Path(a.prices).read_bytes()[:300].decode("utf-8", "replace") if a.prices else ""
        raise SystemExit("价格文件里没有任何价格数据，多半是 key 没设置好或请求被拒绝。文件开头内容："
                         f"\n{head}\n（这段内容不含 key，可以发给 Claude 看）")
    tiers = tuple(t for t in DEFAULT_TIERS if t != "Con") if a.no_consumer else DEFAULT_TIERS
    res, stats = scan(cat, book, buy, sell, fees, haircut, top_n=a.top, tiers=tiers, min_listings=a.min_listings,
                      output_hold_days=a.output_hold_days, valuation=a.valuation,
                      stattrak_modes=(False,) if a.no_stattrak else (False, True), souvenir=not a.no_souvenir)
    idx = cat.by_collection_tier()
    with open(a.out, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["rank", "status", "cash_ev_patient", "cash_ev_instant", "input_cost_all_in", "roi_patient",
                    "stage1_score", "tier", "stattrak", "route", "days_patient", "haircut_patient", "buy_markets",
                    "sell_markets_patient", "recipe",
                    "float_targets", "ev_patient_per_model", "p_profit_patient_per_model", "flags", "item_names"])
        for i, r in enumerate(res, 1):
            per, pp, flags = {}, {}, set()
            if r.get("result"):
                for (fm, pm), c in r["result"]["combos"].items():
                    key = f"{fm.split('_')[1]}+{pm.split('_')[1]}"
                    per[key] = _q(c["ev_net"]) or "UNKNOWN"
                    pp[key] = f"{float(c['p_profit']):.3f}" if c["p_profit"] is not None else "UNKNOWN"
                    for row in c["rows"]:
                        flags.update(f.split(":")[0] for f in row["flags"])
            if r.get("phased_outputs"):
                flags.add("PHASED_OUTPUT_PRICE_UNRELIABLE")
            if r.get("souvenir_inputs"):
                flags.add("SOUVENIR_INPUTS")
            if r["instant"]["bound"] is None:
                flags.add("NO_INSTANT_EXIT")
            b = r.get("bound")
            w.writerow([i, r["status"], _q(b), _q(r["instant"]["bound"]), _q(r["cost"]),
                        "" if b is None else f"{float(b / r['cost']):.4f}", f"{r['stage1']:.2f}", r["tier"],
                        r["stattrak"], "steam_market_now" if r["route_input_days"] == 0 else f"wait_{r['route_input_days']}d",
                        r["patient"]["days"], str(r["patient"]["haircut"]), "/".join(r["buy_markets_used"]), "/".join(r["patient"]["sell_markets_used"]),
                        recipe(r["groups"]), r["float_targets"], json.dumps(per), json.dumps(pp),
                        ";".join(sorted(flags)), item_names_normal(r, idx)])
    if a.knives:
        from .knife import collection_pools, load_specials, scan_knives
        sp = load_specials(a.catalog)
        kpools = collection_pools(a.catalog, sp)
        kres, kstats = scan_knives(cat, sp, kpools, book, buy, sell, fees, haircut,
                                   stattrak_modes=(False,) if a.no_stattrak else (False, True),
                                   output_hold_days=a.output_hold_days, top_n=a.top, valuation=a.valuation)
        stats.update(kstats)
        kout = str(Path(a.out).with_name(Path(a.out).stem + "_knives.csv"))
        with open(kout, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["rank", "status", "cash_ev_patient", "cash_ev_instant", "input_cost_all_in", "roi_patient",
                        "stattrak", "route", "days_patient", "haircut_patient", "recipe", "p_profit_patient_min",
                        "unknown_outputs", "flags", "item_names"])
            for i, r in enumerate(kres, 1):
                b = r["patient"]["bound"]
                pps = [c["p_profit"] for c in r["patient"]["result"]["combos"].values() if c["p_profit"] is not None]
                unk = sorted({row["name"] for c in r["patient"]["result"]["combos"].values() for row in c["rows"]
                              if row["value"] is None})
                w.writerow([i, r["patient"]["status"], _q(b), _q(r["instant"]["bound"]), _q(r["cost"]),
                            "" if b is None else f"{float(b / r['cost']):.4f}", r["stattrak"],
                            "steam_market_now" if r["route_input_days"] == 0 else f"wait_{r['route_input_days']}d",
                            r["patient"]["days"], str(r["patient"]["haircut"]), recipe(r["groups"]),
                            f"{float(min(pps)):.3f}" if pps else "", len(unk),
                            "PHASED_PRICE_UNRELIABLE" if r["phased_outputs"] else "", item_names_knife(r, kpools)])
        stats["knives_out"] = kout
        stats["knives_positive_patient"] = sum(1 for r in kres if (r["patient"]["bound"] or 0) > 0)
    summary = {"price_source": book.source, "price_sha256": book.sha256, "MOCK_DATA": book.mock,
               "catalog_sha256": cat.source_sha256, "catalog_skins": len(cat.skins), "catalog_skipped": cat.skipped,
               "buy": buy, "sell": sell, "valuation": a.valuation, "haircut": "hold_model" if haircut is None else str(haircut),
               "wallet_ratio": fees["platforms"].get("steam_cny", {}).get("cash_per_price_unit"), "min_listings": a.min_listings, **stats,
               "positive_patient": sum(1 for r in res if r["patient"]["bound"] is not None and r["patient"]["bound"] > 0),
               "positive_instant": sum(1 for r in res if r["instant"]["bound"] is not None and r["instant"]["bound"] > 0),
               "strong_candidates_roi8_instant_pos": sum(
                   1 for r in res if r["patient"]["bound"] is not None and r["patient"]["bound"] / r["cost"] >= Decimal("0.08")
                   and r["instant"]["bound"] is not None and r["instant"]["bound"] > 0),
               "positive_both": sum(1 for r in res if r["patient"]["bound"] is not None and r["patient"]["bound"] > 0
                                    and r["instant"]["bound"] is not None and r["instant"]["bound"] > 0),
               "bids_dropped_above_ask": getattr(book, "dropped_bids", None),
               "souvenir_inputs": not a.no_souvenir, "tiers": list(tiers),
               "seconds": round(time.time() - t0, 1), "out": a.out, "engine": E.REF_VERSION}
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return summary


if __name__ == "__main__":
    main()
