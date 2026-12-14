"""Cross-check SteamDT prices against a CSPriceAPI snapshot (for the 48-hour CSPriceAPI test key).

    # one request, saves the whole price list (key read from ~/.cspriceapi_key, never printed)
    python3 -m pycson_scan.crosscheck fetch --out ~/pycson_prices/cspriceapi_1.json
    # compare with a finished (or partly finished) SteamDT snapshot
    python3 -m pycson_scan.crosscheck compare --steamdt ~/pycson_prices/snap1 --cspriceapi ~/pycson_prices/cspriceapi_1.json

Only markets present in both sources are compared (same CNY markets: buff163, youpin, c5game). Output: per market the
number of shared items, median and 90th-percentile relative difference, share within 2% / 5%, and a CSV of the
largest disagreements, which are the items whose prices the scanner should not trust without a manual look.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import statistics
import sys
import urllib.error
import urllib.request
from pathlib import Path

from .prices import load_cspriceapi_latest

URL = "https://api.cspriceapi.com/v1/prices/latest"
CNY_MARKETS = ("buff163", "youpin", "c5game")


def fetch(key: str, out: Path, opener=urllib.request.urlopen, timeout: int = 120) -> dict:
    req = urllib.request.Request(URL, headers={"x-api-key": key, "Accept": "application/json",
                                               "User-Agent": "pycson-crosscheck/0.4.1"})
    try:
        with opener(req, timeout=timeout) as r:
            raw = r.read()
    except urllib.error.HTTPError as e:
        body = e.read()[:300].decode("utf-8", "replace") if hasattr(e, "read") else ""
        return {"ok": False, "http": e.code, "body_head": body}
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    tmp.write_bytes(raw)
    tmp.replace(out)
    try:
        n = len((json.loads(raw).get("items") or {}))
    except Exception:
        n = None
    return {"ok": n is not None and n > 0, "bytes": len(raw), "items": n,
            "sha256": hashlib.sha256(raw).hexdigest(), "out": str(out),
            "body_head": None if n else raw[:300].decode("utf-8", "replace")}


def _q(xs, q):
    xs = sorted(xs)
    i = (len(xs) - 1) * q
    lo, hi = int(i), min(int(i) + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (i - lo)


def compare(steam_book, csp_book, markets=CNY_MARKETS, top: int = 50):
    summary, worst = {}, []
    for m in markets:
        diffs = []
        for name, d in csp_book.prices.items():
            b = d.get(m)
            a = steam_book.ask(name, m)
            if a is None or b is None:
                continue
            rel = float(abs(a - b) / b)
            diffs.append(rel)
            worst.append((rel, m, name, str(a), str(b)))
        if not diffs:
            summary[m] = {"shared_items": 0}
            continue
        summary[m] = {"shared_items": len(diffs), "median_rel_diff": round(statistics.median(diffs), 4),
                      "p90_rel_diff": round(_q(diffs, 0.9), 4),
                      "within_2pct": round(sum(x <= 0.02 for x in diffs) / len(diffs), 3),
                      "within_5pct": round(sum(x <= 0.05 for x in diffs) / len(diffs), 3)}
    worst.sort(reverse=True)
    return summary, worst[:top]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["fetch", "compare"])
    ap.add_argument("--key-file", default=str(Path.home() / ".cspriceapi_key"))
    ap.add_argument("--out", default=str(Path.home() / "pycson_prices" / "cspriceapi_1.json"))
    ap.add_argument("--steamdt")
    ap.add_argument("--cspriceapi")
    ap.add_argument("--report", default=None, help="CSV of the largest disagreements (default next to --cspriceapi)")
    a = ap.parse_args(argv)
    if a.cmd == "fetch":
        kf = Path(a.key_file).expanduser()
        key = kf.read_text(encoding="utf-8").strip() if kf.exists() else ""
        if not key:
            sys.exit(f"key 文件不存在或是空的：{kf}")
        r = fetch(key, Path(a.out).expanduser())
        print(json.dumps(r, ensure_ascii=False, indent=1))
        if not r.get("ok"):
            sys.exit("没有拿到价格。把上面的内容发给 Claude（不含 key）。")
        return r
    if not (a.steamdt and a.cspriceapi):
        sys.exit("compare 需要 --steamdt 和 --cspriceapi")
    from .steamdt import load as load_steamdt
    sb = load_steamdt(Path(a.steamdt).expanduser())
    cb = load_cspriceapi_latest(Path(a.cspriceapi).expanduser())
    summary, worst = compare(sb, cb)
    rep = Path(a.report).expanduser() if a.report else Path(a.cspriceapi).expanduser().with_name("crosscheck_worst.csv")
    with open(rep, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["rel_diff", "market", "item", "steamdt_ask", "cspriceapi_price"])
        for row in worst:
            w.writerow([f"{row[0]:.4f}", *row[1:]])
    res = {"steamdt": sb.source, "cspriceapi": cb.source, "markets": summary, "worst_csv": str(rep)}
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return res


if __name__ == "__main__":
    main()
