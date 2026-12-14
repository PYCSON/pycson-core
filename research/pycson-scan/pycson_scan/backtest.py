"""Historical backtest of blind (band-level) contracts from SteamDT daily K-lines (v0.6.2).

Question: after allowing for listing depth, how often did contracts worth doing exist in the past year, of which
kind, for how many days in a row, and what were they worth 10 days later?

    python3 -m pycson_scan.backtest run --kline-dir ~/pycson_prices/hist/kline/t2_BUFF --out ~/pycson_prices/bt2 --workers 8
    python3 -m pycson_scan.backtest progress --out ~/pycson_prices/bt2
    python3 -m pycson_scan.backtest report --out ~/pycson_prices/bt2

What changed against v0.6 (first run, 2026-11-28):
  * prices are the daily CLOSE (K-line rows are [time, open, close, high, low]);
  * Souvenir inputs only from 2026-05-22: the game allowed them in trade-ups with the 2026-05-21 update. Before
    that the first run counted contracts that could not be made;
  * two depth scenarios per day, because history has no listing counts:
      "floor"  : 10 units at the day's price (optimistic, what the first run assumed);
      "ladder3": 3 units at the day's price, the rest at +15% (the one real depth check so far);
  * outputs are valued at min(today's close, median of the last 5 closes): a one-day spike is not a sale price;
  * each contract carries the same score as the nightly solve (expected profit / total standard deviation);
  * days run in parallel (--workers).
Still true: K-lines are per wear band, so only blind contracts are tested (no float picking); there is no bid
history. `realised_profit` values each contract's outputs `--forward` days later at that day's close.
Resumable: one JSON per day and scenario. Disk guard: stops when < 200 MB free.
"""
from __future__ import annotations

import argparse
import csv
import json
import shutil
import statistics
import sys
import time
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from .calibrate import daily, iter_kline_files, load_kline_file, parse_ohlc, parse_rows
from .catalog import WEAR_NAMES, load_catalog
from .prices import PriceBook
from .solver import build_groups, risk_stats

ROOT = Path(__file__).resolve().parent.parent
MIN_FREE = 200 * 1024 * 1024
MARKET = "buff163"
SOUVENIR_FROM = "2026-05-22"          # first full day after the 2026-05-21 update (souvenirs allowed as inputs)
SCENARIOS = {"floor": dict(depth="floor"), "ladder3": dict(depth="ladder", unknown_count_qty=3, depth_step=0.15)}
_G = {}                                # shared with forked workers


def day_of(date: str) -> int:
    import calendar
    return calendar.timegm(time.strptime(date, "%Y-%m-%d")) // 86400


def date_of(day: int) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(day * 86400))


def load_history(kline_dir, window: int | None = None) -> dict[str, dict[int, float]]:
    """name -> {unix day: close}. window keeps each item's most recent `window` days (memory)."""
    hist = {}
    for f in iter_kline_files(kline_dir):
        doc = load_kline_file(f)
        data = (doc.get("response") or {}).get("data")
        rows = parse_ohlc(data)
        s = {ts // 86400: c for ts, _o, c, _h, _l in rows} if rows else daily(parse_rows(data))
        if s and doc.get("name"):
            if window:
                lo = max(s) - window
                s = {d: p for d, p in s.items() if d >= lo}
            hist[sys.intern(doc["name"])] = s
    return hist


def books_at(hist, day: int, max_stale: int = 3, smooth: int = 5):
    """-> (buy book: latest close up to max_stale days old; sell book: min(that, median of last `smooth` closes))"""
    buy, sell = {}, {}
    for name, s in hist.items():
        p = None
        for d in range(day, day - max_stale - 1, -1):
            if d in s:
                p = s[d]
                break
        if p is None:
            continue
        buy[name] = {MARKET: Decimal(str(p))}
        recent = [s[d] for d in range(day - smooth + 1, day + 1) if d in s]
        q = min(p, statistics.median(recent)) if recent else p
        sell[name] = {MARKET: Decimal(str(q))}
    return (PriceBook(buy, f"kline:{day}", str(day), False), PriceBook(sell, f"kline-smooth:{day}", str(day), False))


def _value_later(c, later: PriceBook, keep: float):
    tot = 0.0
    for p, _v, name, w in c.outcomes:
        q = later.ask(("StatTrak™ " if c.stattrak else "") + f"{name} ({WEAR_NAMES[w]})", MARKET)
        if q is None:
            return None
        tot += p * float(q) * keep
    return tot


def run_day(cat, fees, hist, day: int, scenario: str, forward: int, min_cost: float, top: int,
            souvenir_from: int) -> dict:
    buy, sell = books_at(hist, day)
    pf, wd = fees["platforms"][MARKET], fees["withdrawal"][MARKET]
    keep = (1 - float(pf["seller_fee"])) * (1 - float(wd["rate"]))
    hm = fees["assumptions"]["hold_model"]
    drift = max(0.0, -float(hm["drift_per_day"]) * forward)
    groups = build_groups(cat, buy, [MARKET], [MARKET], fees, valuation="ask", min_output_listings=0,
                          drift_haircut=drift, souvenir=day >= souvenir_from, sell_book=sell,
                          **SCENARIOS[scenario])
    later = books_at(hist, day + forward)[0] if forward else None
    rows = []
    for g in groups:
        for c in g.solve(min_profit=0.0, min_cost=min_cost, top=top):
            realised = _value_later(c, later, keep) if later else None
            rk = risk_stats(c, hm, forward or 10)
            rows.append({"tier": c.tier, "st": c.stattrak, "profit": round(c.profit, 2), "cost": round(c.cost, 2),
                         "roi": round(c.roi, 4), "p_win": round(c.p_profit, 3), "worst": round(c.worst, 2),
                         "snr": round(rk["snr"], 3), "souv": any(o.souvenir for o, _ in c.items),
                         "est_units": sum(k for o, k in c.items if o.est),
                         "realised_profit": None if realised is None else round(realised - c.cost, 2),
                         "items": sorted([o.skin, ("S" if o.souvenir else "") + o.label.replace("纪念品 ", "")[:2], k]
                                         for o, k in _merge(c.items))})
    return {"day": day, "date": date_of(day), "scenario": scenario, "items_priced": len(buy.prices),
            "contracts": rows}


def _merge(items):
    """Quoted and estimated units of the same skin / wear are one line in the recipe."""
    m = {}
    for o, k in items:
        key = (o.skin, o.souvenir, o.label.replace("纪念品 ", "")[:2])
        if key in m:
            m[key] = (m[key][0], m[key][1] + k)
        else:
            m[key] = (o, k)
    return list(m.values())


def _work(job):
    day, scenario = job
    g = _G
    f = g["out"] / scenario / f"{day}.json"
    if f.exists():
        return 0
    if shutil.disk_usage(g["out"]).free < MIN_FREE:
        (g["out"] / "STOPPED_disk_guard.txt").write_text("free disk < 200 MB\n")
        return -1
    r = run_day(g["cat"], g["fees"], g["hist"], day, scenario, g["forward"], g["min_cost"], g["top"],
                g["souvenir_from"])
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
    tmp.replace(f)
    return 1


def run(kline_dir, out: Path, days: int, step: int, forward: int, min_cost: float, top: int, catalog, fees,
        workers: int = 1, scenarios=("floor", "ladder3"), souvenir_from: str = SOUVENIR_FROM) -> dict:
    for sc in scenarios:
        (out / sc).mkdir(parents=True, exist_ok=True)
    hist = load_history(kline_dir, window=days + forward + 10)
    if not hist:
        sys.exit("没有读到任何 K 线：检查 --kline-dir")
    last = max(max(s) for s in hist.values())
    first = max(last - days, min(min(s) for s in hist.values())) + 5
    todo = [(d, sc) for d in range(first, last - forward + 1, step) for sc in scenarios]
    (out / "plan.json").write_text(json.dumps({"first": first, "last": last, "step": step, "forward": forward,
                                               "jobs": len(todo), "items": len(hist), "scenarios": list(scenarios),
                                               "souvenir_from": souvenir_from}), encoding="utf-8")
    _G.update(out=out, cat=catalog, fees=fees, hist=hist, forward=forward, min_cost=min_cost, top=top,
              souvenir_from=day_of(souvenir_from))
    if workers > 1:
        import multiprocessing as mp
        with mp.get_context("fork").Pool(workers) as pool:
            res = list(pool.imap_unordered(_work, todo, chunksize=1))
    else:
        res = [_work(j) for j in todo]
    done = sum(1 for d, sc in todo if (out / sc / f"{d}.json").exists())
    if done >= len(todo):
        (out / "BT_DONE.txt").write_text(time.strftime("%Y-%m-%d %H:%M:%S\n"))
    return {"done": done, "total": len(todo), "stopped": -1 in res}


def _family(c) -> str:
    main = max(c["items"], key=lambda t: t[2])
    return f"{c['tier']}\t{'ST' if c['st'] else ''}\t{'纪念品 ' if main[1].startswith('S') else ''}{main[0]}"


def report(out: Path, min_profit: float = 20.0, min_roi: float = 0.05, min_snr: float = 0.0, zh=None) -> dict:
    """Per scenario: how many days had a contract worth doing, by month and kind; which families recur; how long
    the same family stays qualified; what it was worth `forward` days later."""
    zh = zh or {}
    plan = json.loads((out / "plan.json").read_text(encoding="utf-8"))
    step, summary = plan["step"], {"threshold": {"min_profit": min_profit, "min_roi": min_roi, "min_snr": min_snr},
                                   "plan": plan, "scenarios": {}}
    fam_rows, month_rows, day_rows = [], [], []
    for sc in plan["scenarios"]:
        days = sorted((json.loads(p.read_text(encoding="utf-8")) for p in (out / sc).glob("*.json")),
                      key=lambda r: r["day"])
        fam, months, open_ep, lens = defaultdict(list), defaultdict(lambda: defaultdict(list)), {}, []
        with_any = 0
        for r in days:
            good = [c for c in r["contracts"] if c["profit"] >= min_profit and c["roi"] >= min_roi
                    and c.get("snr", 0) >= min_snr]
            best_by_fam = {}
            for c in good:
                k = _family(c)
                if k not in best_by_fam or c["profit"] > best_by_fam[k]["profit"]:
                    best_by_fam[k] = c
            with_any += bool(best_by_fam)
            best = max(best_by_fam.values(), key=lambda c: c["profit"], default=None)
            day_rows.append([sc, r["date"], len(best_by_fam), best["profit"] if best else 0,
                             best["roi"] if best else 0, best.get("snr") if best else "",
                             best.get("realised_profit") if best else "",
                             _family(best).replace("\t", " ") if best else ""])
            for k, c in best_by_fam.items():
                fam[k].append((r["day"], c))
                months[r["date"][:7]]["纪念品" if c["souv"] else "普通/StatTrak"].append(c)
            for k in list(open_ep):
                if k not in best_by_fam:
                    lens.append(open_ep.pop(k))
            for k in best_by_fam:
                open_ep[k] = open_ep.get(k, 0) + step
        lens += list(open_ep.values())
        real = [c["realised_profit"] for xs in fam.values() for _d, c in xs if c.get("realised_profit") is not None]
        lens.sort()
        summary["scenarios"][sc] = {
            "days_computed": len(days), "days_with_a_qualifying_family": with_any,
            "share_of_days": round(with_any / len(days), 3) if days else None,
            "family_days_total": sum(len(v) for v in fam.values()), "distinct_families": len(fam),
            "episodes": len(lens), "episode_length_days_median": lens[len(lens) // 2] if lens else None,
            "episodes_3_days_or_more": sum(x >= 3 for x in lens), "episodes_7_days_or_more": sum(x >= 7 for x in lens),
            "realised_profit_median": round(statistics.median(real), 2) if real else None,
            "realised_share_positive": round(sum(x > 0 for x in real) / len(real), 3) if real else None}
        for k, xs in fam.items():
            rl = [c["realised_profit"] for _d, c in xs if c.get("realised_profit") is not None]
            tier, st, name = k.split("\t")
            souv = name.startswith("纪念品 ")
            base = name.replace("纪念品 ", "")
            fam_rows.append([sc, tier, st, ("纪念品 " if souv else "") + zh.get(base, base), len(xs),
                             date_of(min(d for d, _ in xs)), date_of(max(d for d, _ in xs)),
                             round(statistics.median(c["profit"] for _d, c in xs), 2),
                             round(statistics.median(c["cost"] for _d, c in xs), 2),
                             round(statistics.median(c.get("snr", 0) for _d, c in xs), 3),
                             round(statistics.median(rl), 2) if rl else "",
                             round(sum(x > 0 for x in rl) / len(rl), 2) if rl else "", len(rl)])
        for m in sorted(months):
            for kind, cs in sorted(months[m].items()):
                rl = [c["realised_profit"] for c in cs if c.get("realised_profit") is not None]
                month_rows.append([sc, m, kind, len(cs), round(statistics.median(c["profit"] for c in cs), 2),
                                   round(statistics.median(rl), 2) if rl else "",
                                   round(sum(x > 0 for x in rl) / len(rl), 2) if rl else ""])

    def dump(name, header, rows):
        with open(out / name, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh)
            w.writerow(header)
            w.writerows(rows)
    dump("bt2_days.csv", ["情景", "日期", "合格家族数", "最好利润", "最好回报率", "最好评分", "最好的10天后实际利润", "最好的家族"],
         day_rows)
    dump("bt2_families.csv", ["情景", "档次", "StatTrak", "主要材料", "合格天数", "首次", "末次", "利润中位数", "成本中位数",
                              "评分中位数", "10天后实际利润中位数", "实际为正的比例", "有实际结果的天数"],
         sorted(fam_rows, key=lambda r: (r[0], -r[4])))
    dump("bt2_months.csv", ["情景", "月份", "类型", "家族×天数", "利润中位数", "10天后实际利润中位数", "实际为正的比例"], month_rows)
    (out / "bt2_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    return summary


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "progress", "report"])
    ap.add_argument("--kline-dir")
    ap.add_argument("--out", required=True)
    ap.add_argument("--days", type=int, default=365)
    ap.add_argument("--step", type=int, default=1)
    ap.add_argument("--forward", type=int, default=10, help="also value outputs this many days later")
    ap.add_argument("--min-cost", type=float, default=50.0)
    ap.add_argument("--top", type=int, default=15)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--souvenir-from", default=SOUVENIR_FROM)
    ap.add_argument("--min-profit", type=float, default=20.0)
    ap.add_argument("--min-roi", type=float, default=0.05)
    ap.add_argument("--min-snr", type=float, default=0.0)
    ap.add_argument("--catalog", default=str(ROOT / "data" / "bymykel_skins_376d8bd.json"))
    ap.add_argument("--fees", default=str(ROOT / "fees.json"))
    a = ap.parse_args(argv)
    out = Path(a.out).expanduser()
    if a.cmd == "progress":
        plan = json.loads((out / "plan.json").read_text(encoding="utf-8")) if (out / "plan.json").exists() else {}
        got = sum(len(list((out / sc).glob("*.json"))) for sc in plan.get("scenarios", []))
        total = plan.get("jobs", 0)
        flags = " ".join(p.name for p in out.glob("*.txt")) if out.exists() else ""
        print(f"回测完成 {got}/{total or '?'} ({got * 100 // total if total else 0}%)  {flags}")
        return
    zh_p = ROOT / "data" / "zh_names.json"
    zh = json.loads(zh_p.read_text(encoding="utf-8")) if zh_p.exists() else {}
    if a.cmd == "report":
        print(json.dumps(report(out, a.min_profit, a.min_roi, a.min_snr, zh), ensure_ascii=False, indent=1))
        return
    if not a.kline_dir:
        sys.exit("run 需要 --kline-dir")
    cat = load_catalog(a.catalog)
    fees = json.loads(Path(a.fees).read_text(encoding="utf-8"))
    print(json.dumps(run(Path(a.kline_dir).expanduser(), out, a.days, a.step, a.forward, a.min_cost, a.top, cat, fees,
                         workers=a.workers, souvenir_from=a.souvenir_from), ensure_ascii=False))


if __name__ == "__main__":
    main()
