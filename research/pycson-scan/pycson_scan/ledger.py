"""Paper-trade ledger (v0.7): write down every signal automatically, then check it against later prices.

    python3 -m pycson_scan.ledger record --json ~/pycson_prices/solve_snap5.json
    python3 -m pycson_scan.ledger mark   --steamdt ~/pycson_prices/snap6,~/pycson_prices/snap6_refresh
    python3 -m pycson_scan.ledger report

record  appends the contracts of a solve (--json output of pycson_scan.solve) to signals.jsonl, once each.
mark    re-prices every recorded signal with a later snapshot and appends one line per signal to marks.jsonl:
          held    = what the outputs are worth now (same realistic exit price, expectation over the outputs)
                    minus what the inputs cost when the signal was written down  -> did the paper trade pay?
          reentry = the same value minus what the inputs cost NOW (cheapest quote) -> is the signal still there?
report  compares prediction and outcome per family (main input) and by age of the signal.

Nothing here buys or sells. It is the memory of the system: which kinds of signal keep their promise.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
import time
from pathlib import Path

from .catalog import load_catalog
from .solver import pool_values, wear_at

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DIR = "~/pycson_prices/ledger"


def signal_id(rec: dict) -> str:
    items = sorted((i["skin"], i.get("band") or f"{i['float']:.6f}", i["souvenir"], i["qty"], i["src"]) for i in rec["items"])
    raw = json.dumps([rec.get("snapshot"), rec["tier"], rec["stattrak"], round(rec["A"], 6), items], ensure_ascii=False)
    return hashlib.sha1(raw.encode()).hexdigest()[:12]


def family(rec: dict) -> str:
    main = max(rec["items"], key=lambda it: (it["qty"], it["price"]))
    return ("ST " if rec["stattrak"] else "") + ("纪念品 " if main["souvenir"] else "") + main["skin"]


def _read(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def _append(path: Path, rows: list[dict]):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


def record(ledger: Path, doc: dict, top: int = 50, min_profit: float = 0.0, min_score: float = 0.0,
           note: str = "", per_family: int = 1, min_gap_hours: float = 6.0) -> dict:
    """doc = the --json output of pycson_scan.solve. Keeps the best `per_family` contracts of each family (many
    contracts differ only in one filler item; counting them all would count one idea many times) and does not
    write a family again within min_gap_hours (a watcher re-solves every few minutes).
    Returns {"new": n, "known": m}."""
    old = _read(ledger / "signals.jsonl")
    known = {r["id"] for r in old}
    last_seen = {}
    for r in old:
        last_seen[r["family"]] = max(last_seen.get(r["family"], 0), r["time"])
    when = int(doc.get("data_time") or doc.get("created") or time.time())
    new, dup, per = [], 0, {}
    cands = [c for c in doc.get("contracts", []) if c["profit"] > min_profit and c["score"] >= min_score]
    for c in sorted(cands, key=lambda c: -c["score"]):
        if len(new) >= top:
            break
        fam, sid = family(c), signal_id(c)
        if per.get(fam, 0) >= per_family:
            continue
        per[fam] = per.get(fam, 0) + 1
        if sid in known or 0 <= when - last_seen.get(fam, -1e18) < min_gap_hours * 3600:
            dup += 1
            continue
        known.add(sid)
        new.append({"id": sid, "time": when, "family": fam, "note": note, **c})
    _append(ledger / "signals.jsonl", new)
    return {"new": len(new), "known": dup}


class Pricer:
    """Current net value of outputs and current cheapest cost of inputs, from one price book."""

    def __init__(self, catalog, book, buy, sell, fees, valuation: str = "real", min_output_listings: int = 3):
        self.cat, self.book, self.buy, self.sell, self.fees = catalog, book, buy, sell, fees
        self.vm = "real" if valuation == "real" else "patient"
        self.by = {s.name: s for s in catalog.skins}
        self.idx = catalog.by_collection_tier()
        pl = fees.get("platforms", {})
        self.mult = {m: (1 + float(pl.get(m, {}).get("buyer_fee", "0"))) *
                        float(pl.get(m, {}).get("cash_per_price_unit", "1")) for m in buy}
        self._v, self.mol = {}, min_output_listings

    def value(self, skin: str, wear: str, stattrak: bool):
        s = self.by.get(skin)
        if s is None:
            return None
        k = (s.collection, s.tier, stattrak)
        if k not in self._v:
            pool = [o for o in self.idx.get((s.collection, s.tier), []) if o.stattrak or not stattrak]
            self._v[k] = pool_values(pool, self.book, self.sell, stattrak, self.fees, self.vm, self.mol)
        return self._v[k].get(skin, {}).get(wear)

    def cost(self, skin: str, band: str, stattrak: bool, souvenir: bool):
        s = self.by.get(skin)
        if s is None:
            return None
        mhn = s.market_hash_name(band, stattrak=stattrak, souvenir=souvenir and not stattrak)
        q = [float(p) * self.mult[m] for m in self.buy if (p := self.book.ask(mhn, m)) is not None]
        return min(q) if q else None


def mark(ledger: Path, pricer: Pricer, when: int, snapshot: str) -> dict:
    sigs = _read(ledger / "signals.jsonl")
    done = {(m["id"], m["snapshot"]) for m in _read(ledger / "marks.jsonl")}
    rows, skipped = [], 0
    for s in sigs:
        if (s["id"], snapshot) in done or when <= s["time"]:
            continue
        val = 0.0
        for o in s["outcomes"]:
            v = pricer.value(o["skin"], o["wear"], s["stattrak"])
            if v is None:
                val = None
                break
            val += o["p"] * v
        if val is None:
            skipped += 1
            continue
        cost_now = 0.0
        for i in s["items"]:
            c = pricer.cost(i["skin"], i.get("band") or wear_at(i["float"]), s["stattrak"], i["souvenir"])
            if c is None:
                cost_now = None
                break
            cost_now += c * i["qty"]
        rows.append({"id": s["id"], "time": when, "snapshot": snapshot, "age_days": round((when - s["time"]) / 86400, 2),
                     "value_now": round(val, 2), "held": round(val - s["cost"], 2),
                     "cost_now": None if cost_now is None else round(cost_now, 2),
                     "reentry": None if cost_now is None else round(val - cost_now, 2)})
    _append(ledger / "marks.jsonl", rows)
    return {"marked": len(rows), "no_price": skipped, "signals": len(sigs)}


AGES = ((0, 3, "0-3天"), (3, 7, "3-7天"), (7, 14, "7-14天"), (14, 1e9, "14天以上"))


def report(ledger: Path, zh: dict | None = None, out: Path | None = None) -> dict:
    zh = zh or {}
    sigs = {s["id"]: s for s in _read(ledger / "signals.jsonl")}
    marks = _read(ledger / "marks.jsonl")
    last = {}
    for m in marks:                       # the latest mark of each signal
        if m["id"] in sigs and (m["id"] not in last or m["time"] > last[m["id"]]["time"]):
            last[m["id"]] = m

    def agg(pairs):
        n = len(pairs)
        if not n:
            return None
        held = [m["held"] for _s, m in pairs]
        return {"signals": n, "predicted_mean": round(sum(s["profit"] for s, _m in pairs) / n, 2),
                "held_mean": round(sum(held) / n, 2), "held_positive_share": round(sum(h > 0 for h in held) / n, 3),
                "kept_share_of_prediction": round(sum(held) / max(1e-9, sum(s["profit"] for s, _m in pairs)), 3),
                "still_open_share": round(sum((m["reentry"] or -1) > 0 for _s, m in pairs) / n, 3)}

    pairs = [(sigs[i], m) for i, m in last.items()]
    by_age = {name: agg([(s, m) for s, m in pairs if lo <= m["age_days"] < hi]) for lo, hi, name in AGES}
    fams = {}
    for s, m in pairs:
        fams.setdefault(s["family"], []).append((s, m))
    fam_rows = sorted(((f, agg(p)) for f, p in fams.items()), key=lambda t: -t[1]["signals"])
    res = {"signals": len(sigs), "marked": len(pairs), "all": agg(pairs),
           "by_age": {k: v for k, v in by_age.items() if v}, "families": len(fams)}
    if out:
        with open(out, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh)
            w.writerow(["家族（主材料）", "信号数", "当时预测的平均利润", "按后来价格的平均利润", "后来仍为正的比例",
                        "兑现比例（后来÷预测）", "现在按最低价重做仍为正的比例"])
            for f, a in fam_rows:
                pre = next((x for x in ("ST ", "纪念品 ") if f.startswith(x)), "")
                base = f[len(pre):]
                w.writerow([pre + zh.get(base, base), a["signals"], a["predicted_mean"], a["held_mean"],
                            a["held_positive_share"], a["kept_share_of_prediction"], a["still_open_share"]])
    return res


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["record", "mark", "report"])
    ap.add_argument("--ledger", default=DEFAULT_DIR)
    ap.add_argument("--json", default=None, help="record: the --json file written by pycson_scan.solve")
    ap.add_argument("--top", type=int, default=50)
    ap.add_argument("--min-profit", type=float, default=0.0)
    ap.add_argument("--min-score", type=float, default=0.0)
    ap.add_argument("--note", default="")
    ap.add_argument("--per-family", type=int, default=1)
    ap.add_argument("--min-gap-hours", type=float, default=6.0)
    ap.add_argument("--steamdt", default=None, help="mark: snapshot folders, comma-separated")
    ap.add_argument("--catalog", default=str(ROOT / "data" / "bymykel_skins_376d8bd.json"))
    ap.add_argument("--fees", default=str(ROOT / "fees.json"))
    ap.add_argument("--buy", default="buff163,youpin,c5game")
    ap.add_argument("--sell", default="buff163,youpin,c5game")
    ap.add_argument("--out", default=None, help="report: also write a per-family CSV")
    a = ap.parse_args(argv)
    led = Path(a.ledger).expanduser()
    if a.cmd == "record":
        if not a.json:
            sys.exit("record 需要 --json")
        print(json.dumps(record(led, json.loads(Path(a.json).expanduser().read_text(encoding="utf-8")), a.top,
                                a.min_profit, a.min_score, a.note, a.per_family,
                                a.min_gap_hours), ensure_ascii=False))
    elif a.cmd == "mark":
        if not a.steamdt:
            sys.exit("mark 需要 --steamdt")
        from .solve import data_time
        from .steamdt import load_many
        dirs = [d for d in a.steamdt.split(",") if d.strip()]
        book = load_many(dirs)
        fees = json.loads(Path(a.fees).read_text(encoding="utf-8"))
        pr = Pricer(load_catalog(a.catalog), book, a.buy.split(","), a.sell.split(","), fees)
        print(json.dumps(mark(led, pr, data_time(dirs), book.source), ensure_ascii=False))
    else:
        zh_p = ROOT / "data" / "zh_names.json"
        zh = json.loads(zh_p.read_text(encoding="utf-8")) if zh_p.exists() else {}
        print(json.dumps(report(led, zh, Path(a.out).expanduser() if a.out else None), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
