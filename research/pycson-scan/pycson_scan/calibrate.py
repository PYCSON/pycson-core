"""Hold-risk calibration from SteamDT item K-lines (collected with `steamdt kline`).

    python3 -m pycson_scan.calibrate --kline-dir ~/pycson_prices/hist1/kline/t1_BUFF --out ~/pycson_prices/hold_model.json

The K-line row format is not documented. The parser accepts either lists ([timestamp, price, ...]: the first number
> 1e9 is the timestamp (ms if > 1e12), the next positive number is the price) or dicts (time/timestamp/t and
close/price/c/p keys). `steamdt kline-sample` shows the real format; if it differs, this parser is the one place
to change.
Output: 7-day log-return statistics overall and by price band, and a suggested hold_model (drift_per_day,
vol_per_day) to use with `cli --hold-model <file>`.
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
from pathlib import Path

BANDS = ((0, 10), (10, 100), (100, 1000), (1000, float("inf")))


def _num(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def parse_rows(data) -> list[tuple[int, float]]:
    """-> sorted [(unix_seconds, price)]"""
    out = []
    for row in data or []:
        ts = price = None
        if isinstance(row, dict):
            for k in ("timestamp", "time", "t", "date"):
                if k in row and _num(row[k]) is not None:
                    ts = _num(row[k]); break
            for k in ("close", "price", "c", "p", "sellPrice"):
                if k in row and _num(row[k]) is not None:
                    price = _num(row[k]); break
        elif isinstance(row, (list, tuple)):
            vals = [_num(v) for v in row]
            for i, v in enumerate(vals):
                if v is not None and v > 1e9:
                    ts = v
                    price = next((w for w in vals[i + 1:] if w is not None and w > 0), None)
                    break
        if ts is None or price is None or price <= 0:
            continue
        if ts > 1e12:
            ts /= 1000
        out.append((int(ts), price))
    return sorted(out)


def parse_ohlc(data) -> list[tuple[int, float, float, float, float]]:
    """SteamDT K-line rows are [timestamp, open, close, high, low] (seen 2026-11-28: each row's open equals the
    previous row's close; high/low bracket both). -> sorted [(unix_seconds, open, close, high, low)]"""
    out = []
    for row in data or []:
        if not isinstance(row, (list, tuple)) or len(row) < 5:
            continue
        v = [_num(x) for x in row[:5]]
        if any(x is None for x in v) or min(v[1:]) <= 0:
            continue
        ts = v[0] / 1000 if v[0] > 1e12 else v[0]
        out.append((int(ts), v[1], v[2], v[3], v[4]))
    return sorted(out)


def daily(rows) -> dict[int, float]:
    """day index -> last price of that day"""
    d = {}
    for ts, p in rows:
        d[ts // 86400] = p
    return d


def returns_7d(series: dict[int, float]) -> list[tuple[float, float]]:
    """[(start_price, log return over 7 days)] for every day with a price 7 days later"""
    return [(p, math.log(series[t + 7] / p)) for t, p in series.items() if t + 7 in series]


def _q(xs, q):
    xs = sorted(xs)
    if not xs:
        return None
    i = (len(xs) - 1) * q
    lo, hi = math.floor(i), math.ceil(i)
    return xs[lo] + (xs[hi] - xs[lo]) * (i - lo)


def summarize(rets: list[float]) -> dict:
    if len(rets) < 20:
        return {"n": len(rets), "note": "too few points"}
    return {"n": len(rets), "median": _q(rets, 0.5), "mean": statistics.fmean(rets),
            "p05": _q(rets, 0.05), "p16": _q(rets, 0.16), "p84": _q(rets, 0.84), "p95": _q(rets, 0.95),
            "robust_sd": (_q(rets, 0.84) - _q(rets, 0.16)) / 2}


def iter_kline_files(kline_dir):
    return sorted(p for p in Path(kline_dir).iterdir()
                  if p.name.endswith((".json", ".json.gz")) and p.name != "names.json")


def load_kline_file(f: Path) -> dict:
    if f.name.endswith(".gz"):
        import gzip
        return json.loads(gzip.decompress(f.read_bytes()).decode("utf-8"))
    return json.loads(f.read_text(encoding="utf-8"))


def calibrate(kline_dir: Path, last_days: int | None = 180) -> dict:
    all_r, band_r, items, used = [], {b: [] for b in BANDS}, 0, 0
    for f in iter_kline_files(kline_dir):
        doc = load_kline_file(f)
        s = daily(parse_rows((doc.get("response") or {}).get("data")))
        items += 1
        if last_days and s:
            end = max(s)
            s = {t: p for t, p in s.items() if t > end - last_days}
        r = returns_7d(s)
        if r:
            used += 1
        for p, x in r:
            all_r.append(x)
            for b in BANDS:
                if b[0] <= p < b[1]:
                    band_r[b].append(x)
    overall = summarize([x for x in all_r])
    res = {"items_files": items, "items_with_returns": used, "window_days": last_days, "overall_7d_logret": overall,
           "by_start_price_cny": {f"{lo}-{hi}": summarize(v) for (lo, hi), v in band_r.items()}}
    if overall.get("median") is not None:
        res["suggested_hold_model"] = {"drift_per_day": f"{overall['median'] / 7:.6f}",
                                       "vol_per_day": f"{overall['robust_sd'] / math.sqrt(7):.6f}",
                                       "source": f"calibrate.py on {kline_dir} ({used} items, last {last_days} days)"}
    return res


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--kline-dir", required=True)
    ap.add_argument("--out", default="hold_model.json")
    ap.add_argument("--last-days", type=int, default=180)
    a = ap.parse_args(argv)
    res = calibrate(Path(a.kline_dir).expanduser(), a.last_days)
    Path(a.out).expanduser().write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
