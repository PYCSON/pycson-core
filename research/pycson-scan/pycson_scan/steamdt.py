"""SteamDT open-platform collector and loader (stdlib only).

Docs (read 2026-10-31): https://doc.steamdt.com/  -- base URL https://open.steamdt.com, header
an `Authorization` header with the scheme "Bearer" followed by the API key; batch price  POST /open/cs2/v1/price/batch  {"marketHashNames": [...]}
(1 call/minute; up to 100 names per call per a third-party README -- the official page does not state the max).
Response: data[].marketHashName, data[].dataList[] {platform, sellPrice, sellCount, biddingPrice, biddingCount,
updateTime}. Rate-limit error code 4005 (third-party README).

Official permission table (doc.steamdt.com/6369437m0, read 2026-10-31): price/batch 1/min, price/single 60/min,
item kline 120/min, base info 1/day. Kline platforms (ItemKlineAO): ALL, BUFF, YOUPIN, C5, STEAM, HALOSKINS; type 1..3
(meaning not documented). Price currency is not documented -> verify with `sample`.

Usage on the user's machine (WSL):
  python3 -m pycson_scan.steamdt collect --out ~/pycson_prices/steamdt_<date>   # resumable
  python3 -m pycson_scan.steamdt progress --out ~/pycson_prices/steamdt_<date>
The key is read from ~/.steamdt_key and never printed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from .catalog import load_catalog
from .prices import PriceBook, _dec

BASE_URL = "https://open.steamdt.com"
BATCH_PATH = "/open/cs2/v1/price/batch"
BATCH_SIZE = 100
INTERVAL_S = 62            # 1 call / minute + margin
PLATFORM_MAP = {"BUFF": "buff163", "YOUPIN": "youpin", "C5": "c5game", "STEAM": "steam_cny", "HALOSKINS": "haloskins",
                "IGXE": "igxe"}   # STEAM -> steam_cny: SteamDT is a CN site, unit assumed CNY until `sample` confirms
KLINE_PATH = "/open/cs2/item/v1/kline"
SAMPLE_NAMES = ["AK-47 | Redline (Field-Tested)", "AWP | Asiimov (Field-Tested)", "M4A1-S | Hot Rod (Factory New)",
                "★ Karambit | Doppler (Factory New)", "Glock-18 | Water Elemental (Minimal Wear)"]
ROOT = Path(__file__).resolve().parent.parent
MIN_FREE_BYTES = 200 * 1024 * 1024


def universe(catalog, specials=None) -> list[str]:
    """All market_hash_names the scanners can use (normal / StatTrak / Souvenir x reachable wears; knives/gloves)."""
    names = set()
    for k in specials or []:
        names.update(k.market_hash_names())
    for s in catalog.skins:
        for w in s.wears():
            names.add(s.market_hash_name(w))
            if s.stattrak:
                names.add(s.market_hash_name(w, stattrak=True))
            if s.souvenir:
                names.add(s.market_hash_name(w, souvenir=True))
    return sorted(names)


def _post(key: str, names: list[str], timeout: int = 60, opener=urllib.request.urlopen, path: str = BATCH_PATH,
          body: dict | None = None) -> dict:
    req = urllib.request.Request(BASE_URL + path, method="POST",
                                 data=json.dumps(body if body is not None else {"marketHashNames": names}).encode(),
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with opener(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def collect(out_dir: Path, key: str, names: list[str], opener=urllib.request.urlopen, sleep=time.sleep,
            interval: int = INTERVAL_S, max_batches: int | None = None) -> dict:
    """Resume only a matching ordered universe with successful, correctly numbered batches."""
    directory = out_dir / "batches"
    directory.mkdir(parents=True, exist_ok=True)
    manifest = out_dir / "universe.json"
    if manifest.exists() and json.loads(manifest.read_text(encoding="utf-8")) != names:
        raise ValueError("different universe: use a new output directory")
    batches = [names[i:i + BATCH_SIZE] for i in range(0, len(names), BATCH_SIZE)]
    expected = {f"{i:05d}.json": chunk for i, chunk in enumerate(batches)}
    existing = list(directory.glob("*.json"))
    for f in existing:
        cached = json.loads(f.read_bytes())
        if (f.name not in expected or cached.get("names") != expected[f.name]
                or cached.get("response", {}).get("success") is not True):
            raise ValueError(f"incompatible cached batch {f.name}: use a new output directory")
    if len(existing) != len(batches):
        (out_dir / "DONE.txt").unlink(missing_ok=True)
    if not manifest.exists():
        temp = manifest.with_suffix(".tmp")
        temp.write_text(json.dumps(names, ensure_ascii=False), encoding="utf-8")
        temp.replace(manifest)
    done = errors = new = 0
    for i, chunk in enumerate(batches):
        f = out_dir / "batches" / f"{i:05d}.json"
        if f.exists():
            done += 1
            continue
        if shutil.disk_usage(out_dir).free < MIN_FREE_BYTES:
            (out_dir / "STOPPED_disk_guard.txt").write_text("free disk < 200 MB\n")
            break
        if max_batches is not None and new >= max_batches:
            break
        for attempt in range(5):
            try:
                doc = _post(key, chunk, opener=opener)
            except urllib.error.HTTPError as e:
                if e.code in (401, 403):
                    (out_dir / "STOPPED_auth.txt").write_text(f"HTTP {e.code}: key rejected\n")
                    return _status(out_dir, len(batches))
                doc = {"success": False, "errorCode": f"HTTP{e.code}"}
            except Exception as e:  # network hiccup
                doc = {"success": False, "errorCode": f"EXC:{type(e).__name__}"}
            if doc.get("success"):
                tmp = f.with_suffix(".tmp")
                tmp.write_text(json.dumps({"fetched_at": int(time.time()), "names": chunk, "response": doc},
                                          ensure_ascii=False), encoding="utf-8")
                tmp.replace(f)
                done += 1
                new += 1
                break
            errors += 1
            with open(out_dir / "errors.log", "a", encoding="utf-8") as lg:
                lg.write(f"{int(time.time())} batch {i} attempt {attempt}: {doc.get('errorCode')} {doc.get('errorMsg', '')}\n")
            sleep(interval * (attempt + 1))   # back off (also covers rate limit 4005)
        sleep(interval)
    st = _status(out_dir, len(batches))
    if st["done"] == st["total"]:
        (out_dir / "DONE.txt").write_text(time.strftime("%Y-%m-%d %H:%M:%S") + "\n")
    return st


def _status(out_dir: Path, total: int) -> dict:
    n = len(list((out_dir / "batches").glob("*.json")))
    return {"done": n, "total": total, "errors": sum(1 for _ in open(out_dir / "errors.log")) if (out_dir / "errors.log").exists() else 0}


def load(out_dir: str | Path) -> PriceBook:
    return _load([Path(out_dir).expanduser()], single=True)


def load_many(dirs) -> PriceBook:
    """Resolve each item/market by collector time, including explicit zero-stock observations."""
    return _load([Path(d).expanduser() for d in dirs], single=False)


def _count(value):
    return value if type(value) is int and value >= 0 else None


def _load(dirs: list[Path], single: bool) -> PriceBook:
    if not dirs:
        raise ValueError("no price directories")
    sources = [f"steamdt:{d.name}" for d in dirs]
    h = hashlib.sha256(b"" if single else "|".join(sources).encode())
    latest = {}
    dropped = 0
    for folder in dirs:
        for f in sorted((folder / "batches").glob("*.json")):
            raw = f.read_bytes()
            h.update(raw)
            batch = json.loads(raw)
            doc = batch["response"]
            if doc.get("success") is not True:
                continue
            # Our collector records Unix seconds. Legacy, undated batches are a fallback only.
            stamp = batch.get("fetched_at")
            if type(stamp) not in (int, float) or not math.isfinite(stamp) or stamp < 0:
                stamp = -1
            for item in doc.get("data") or []:
                name = item.get("marketHashName")
                for e in item.get("dataList") or []:
                    platform = str(e.get("platform") or "").strip()
                    if not name or not platform:
                        continue
                    market = PLATFORM_MAP.get(platform.upper(), f"raw_{platform.lower()}")
                    key = name, market
                    sc, bc = _count(e.get("sellCount")), _count(e.get("biddingCount"))
                    ask = None if sc == 0 else _dec(e.get("sellPrice"))
                    if ask is None and sc != 0:
                        continue  # No usable quote or explicit zero stock was reported.
                    bid = None if bc == 0 else _dec(e.get("biddingPrice"))
                    # Above-ask bids may target a particular float or pattern.
                    if bid is not None and (ask is None or bid > ask):
                        dropped += 1
                        bid = None
                    quote = (ask, bid, sc, bc if bid is not None else None)
                    prev = latest.get(key)
                    if prev is None or stamp > prev[0] or stamp == prev[0] == -1:
                        latest[key] = stamp, quote
                    elif stamp == prev[0] and quote != prev[1]:
                        # Equally recent but conflicting records have no defensible winner.
                        latest[key] = stamp, None

    prices, bids, sell_counts, bid_counts = {}, {}, {}, {}
    conflicts = 0
    for (name, market), (_, quote) in latest.items():
        if quote is None:
            conflicts += 1
            continue
        for field, value in zip((prices, bids, sell_counts, bid_counts), quote):
            if value is not None:
                field.setdefault(name, {})[market] = value
    book = PriceBook(prices, "+".join(sources), h.hexdigest(), mock=False, bids=bids,
                     sell_counts=sell_counts, bid_counts=bid_counts)
    book.dropped_bids = dropped
    book.quote_conflicts = conflicts
    return book


def names_from_results(paths, top: int) -> list[str]:
    """Item names (inputs + every possible output) of the best `top` rows of each results CSV."""
    import csv
    names: list[str] = []
    for p in paths:
        with open(Path(p).expanduser(), encoding="utf-8") as fh:
            for i, row in enumerate(csv.DictReader(fh)):
                if i >= top:
                    break
                names += [n for n in (row.get("item_names") or "").split(";") if n]
    return sorted(set(names))


def sample(key: str, out_dir: Path, opener=urllib.request.urlopen) -> dict:
    """One batch call on a few well-known items; saves the raw reply and returns a readable summary so the user can
    compare prices with what the apps show (confirms platform names and the price unit)."""
    doc = _post(key, SAMPLE_NAMES, opener=opener)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "sample_raw.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    rows = []
    for item in doc.get("data") or []:
        for e in item.get("dataList") or []:
            ut = e.get("updateTime")
            ts = ut / 1000 if isinstance(ut, (int, float)) and ut > 1e12 else ut
            rows.append(f"{item.get('marketHashName')} | {e.get('platform')} | 在售 {e.get('sellPrice')} x{e.get('sellCount')}"
                        f" | 求购 {e.get('biddingPrice')} x{e.get('biddingCount')} | "
                        f"{time.strftime('%m-%d %H:%M', time.localtime(ts)) if isinstance(ts, (int, float)) else ut}")
    return {"success": doc.get("success"), "errorCode": doc.get("errorCode"), "errorMsg": doc.get("errorMsg"),
            "platforms": sorted({str(e.get("platform")) for it in doc.get("data") or [] for e in it.get("dataList") or []}),
            "rows": rows}


def kline_names(catalog, n: int = 600, seed: int = 11) -> list[str]:
    """Seeded sample of normal-quality names across tiers/wears for hold-risk calibration."""
    import random
    rng = random.Random(seed)
    pool = sorted({s.market_hash_name(w) for s in catalog.skins for w in s.wears()})
    return sorted(rng.sample(pool, min(n, len(pool))))


def collect_kline(out_dir: Path, key: str, names: list[str], ktype: int, platform: str = "BUFF",
                  opener=urllib.request.urlopen, sleep=time.sleep, interval: float = 1.0,
                  max_items: int | None = None, gz: bool = False) -> dict:
    """Resumable: kline/<type>_<platform>/<sha1(name)>.json[.gz]; 120/min allowed, default 60/min."""
    import gzip
    d = out_dir / "kline" / f"t{ktype}_{platform}"
    d.mkdir(parents=True, exist_ok=True)
    (d / "names.json").write_text(json.dumps(names, ensure_ascii=False), encoding="utf-8")
    done = new = errors = 0
    for name in names:
        f = d / (hashlib.sha1(name.encode()).hexdigest()[:16] + (".json.gz" if gz else ".json"))
        if f.exists() or f.with_name(f.name.replace(".json.gz", ".json")).exists():
            done += 1
            continue
        if shutil.disk_usage(out_dir).free < MIN_FREE_BYTES:
            (out_dir / "STOPPED_disk_guard.txt").write_text("free disk < 200 MB\n")
            break
        if max_items is not None and new >= max_items:
            break
        for attempt in range(4):
            try:
                doc = _post(key, [], opener=opener, path=KLINE_PATH,
                            body={"marketHashName": name, "type": ktype, "platform": platform})
            except urllib.error.HTTPError as e:
                if e.code in (401, 403):
                    (out_dir / "STOPPED_auth.txt").write_text(f"HTTP {e.code}: key rejected\n")
                    return {"done": done, "total": len(names), "errors": errors}
                doc = {"success": False, "errorCode": f"HTTP{e.code}"}
            except Exception as e:
                doc = {"success": False, "errorCode": f"EXC:{type(e).__name__}"}
            if doc.get("success"):
                tmp = f.with_name(f.name + ".tmp")
                raw = json.dumps({"name": name, "type": ktype, "platform": platform,
                                  "fetched_at": int(time.time()), "response": doc}, ensure_ascii=False).encode("utf-8")
                tmp.write_bytes(gzip.compress(raw) if gz else raw)
                tmp.replace(f)
                done += 1
                new += 1
                break
            errors += 1
            with open(out_dir / "kline_errors.log", "a", encoding="utf-8") as lg:
                lg.write(f"{int(time.time())} {name} attempt {attempt}: {doc.get('errorCode')} {doc.get('errorMsg', '')}\n")
            code = str(doc.get("errorCode"))
            transient = code.startswith(("EXC", "HTTP5", "HTTP429")) or code in ("4005", "429")
            if gz and not transient and attempt >= 1:
                # the API answers but has nothing for this item: record that, so a resume does not ask again
                raw = json.dumps({"name": name, "type": ktype, "platform": platform, "fetched_at": int(time.time()),
                                  "no_data": True, "response": doc}, ensure_ascii=False).encode("utf-8")
                f.write_bytes(gzip.compress(raw))
                done += 1
                new += 1
                break
            sleep(interval * 10 * (attempt + 1))
        sleep(interval)
    return {"done": done, "total": len(names), "errors": errors}


def kline_type_stats(doc) -> dict:
    """Spacing and span of one K-line reply (uses calibrate.parse_rows, which accepts list or dict rows)."""
    from .calibrate import parse_rows
    rows = parse_rows(doc.get("data") if isinstance(doc, dict) else None)
    if len(rows) < 3:
        return {"points": len(rows), "spacing_days": None, "span_days": 0.0}
    gaps = sorted(b[0] - a[0] for a, b in zip(rows, rows[1:]) if b[0] > a[0])
    return {"points": len(rows), "spacing_days": gaps[len(gaps) // 2] / 86400 if gaps else None,
            "span_days": (rows[-1][0] - rows[0][0]) / 86400}


def pick_kline_type(stats: dict[int, dict]) -> int | None:
    """Prefer daily bars with the longest history; else the finest series that still spans >= 30 days."""
    ok = {t: s for t, s in stats.items() if s.get("spacing_days")}
    daily = {t: s for t, s in ok.items() if 0.8 <= s["spacing_days"] <= 1.2}
    if daily:
        return max(daily, key=lambda t: daily[t]["span_days"])
    finer = {t: s for t, s in ok.items() if s["spacing_days"] < 0.8 and s["span_days"] >= 30}
    if finer:
        return max(finer, key=lambda t: finer[t]["span_days"])
    return max(ok, key=lambda t: ok[t]["span_days"]) if ok else None


def kline_all_names(catalog) -> list[str]:
    """Every weapon-skin name the trade-up scanners use (normal / StatTrak / Souvenir), no knives or gloves."""
    return universe(catalog, None)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["collect", "progress", "count", "sample", "kline-sample", "kline", "kline-progress",
                                    "refresh", "kline-all"])
    ap.add_argument("--results", default=None, help="refresh: results CSV(s), comma-separated")
    ap.add_argument("--top", type=int, default=30, help="refresh: best N rows of each results file")
    ap.add_argument("--out", default=str(Path.home() / "pycson_prices" / time.strftime("steamdt_%Y%m%d")))
    ap.add_argument("--key-file", default=str(Path.home() / ".steamdt_key"))
    ap.add_argument("--catalog", default=str(ROOT / "data" / "bymykel_skins_376d8bd.json"))
    ap.add_argument("--max-batches", type=int, default=None, help="small test run, e.g. 2")
    ap.add_argument("--no-knives", action="store_true", help="skip knife/glove names (faster collection)")
    ap.add_argument("--type", type=int, default=1, help="kline type 1..3 (meaning undocumented; see kline-sample)")
    ap.add_argument("--platform", default="BUFF")
    ap.add_argument("--n", type=int, default=600, help="kline: number of sampled items")
    a = ap.parse_args(argv)
    cat = load_catalog(a.catalog)
    specials = None
    if not a.no_knives:
        from .knife import load_specials
        specials = load_specials(a.catalog)
    names = universe(cat, specials)
    out = Path(a.out).expanduser()
    if a.cmd == "count":
        print(json.dumps({"names": len(names), "batches": -(-len(names) // BATCH_SIZE),
                          "minutes_at_1_per_min": -(-len(names) // BATCH_SIZE)}, ensure_ascii=False))
        return
    if a.cmd == "progress":
        total = -(-len(names) // BATCH_SIZE)
        st = _status(out, total) if (out / "batches").exists() else {"done": 0, "total": total, "errors": 0}
        flags = [p.name for p in out.glob("*.txt")] if out.exists() else []
        print(f"完成 {st['done']}/{st['total']} ({st['done'] * 100 // max(st['total'], 1)}%)  错误 {st['errors']}  {' '.join(flags)}")
        return
    if a.cmd == "kline-progress":
        for d in sorted((out / "kline").glob("t*_*")) if (out / "kline").exists() else []:
            nf = d / "names.json"
            total = len(json.loads(nf.read_text(encoding="utf-8"))) if nf.exists() else a.n
            got = len([p for p in d.iterdir() if p.name.endswith((".json", ".json.gz")) and p.name != "names.json"])
            flags = " ".join(p.name for p in out.glob("*.txt"))
            print(f"{d.name}: 完成 {got}/{total} ({got * 100 // max(total, 1)}%)  {flags}")
        return
    key = Path(a.key_file).expanduser().read_text(encoding="utf-8").strip()
    if not key:
        sys.exit("key 文件是空的：~/.steamdt_key")
    if a.cmd == "sample":
        r = sample(key, out)
        print(json.dumps({k: v for k, v in r.items() if k != "rows"}, ensure_ascii=False))
        print("\n".join(r["rows"]) or "（没有数据行）")
        print("请把以上内容发给 Claude，并顺手在 App 里看一眼第一行那件物品的价格，告诉 Claude 是否一致（不要发 key）。")
        return
    if a.cmd == "kline-sample":
        out.mkdir(parents=True, exist_ok=True)
        for t in (1, 2, 3):
            try:
                doc = _post(key, [], path=KLINE_PATH,
                            body={"marketHashName": SAMPLE_NAMES[0], "type": t, "platform": a.platform})
            except Exception as e:
                print(f"type {t}: 失败 {type(e).__name__} {e}")
                continue
            (out / f"kline_sample_t{t}.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
            data = doc.get("data") or []
            print(f"type {t}: success={doc.get('success')} 点数={len(data)} 前2个={json.dumps(data[:2], ensure_ascii=False)[:300]}"
                  f" 最后1个={json.dumps(data[-1:], ensure_ascii=False)[:200]} {doc.get('errorMsg') or ''}")
            time.sleep(1)
        return
    if a.cmd == "refresh":
        if not a.results:
            sys.exit("refresh 需要 --results")
        rn = names_from_results(a.results.split(","), a.top)
        if not rn:
            sys.exit("结果文件里没有 item_names 列或为空：请用 v0.4.3 及以上版本重新扫描")
        print(f"重新拉取 {len(rn)} 件物品，约 {-(-len(rn) // BATCH_SIZE)} 分钟")
        print(json.dumps(collect(out, key, rn), ensure_ascii=False))
        return
    if a.cmd == "kline":
        print(json.dumps(collect_kline(out, key, kline_names(cat, a.n), a.type, a.platform), ensure_ascii=False))
        return
    if a.cmd == "kline-all":
        out.mkdir(parents=True, exist_ok=True)
        tf = out / "kline_type.json"
        if tf.exists():
            ktype = json.loads(tf.read_text(encoding="utf-8"))["type"]
        else:
            stats = {}
            for t in (1, 2, 3):
                try:
                    doc = _post(key, [], path=KLINE_PATH,
                                body={"marketHashName": SAMPLE_NAMES[0], "type": t, "platform": a.platform})
                except Exception as e:
                    stats[t] = {"error": f"{type(e).__name__}"}
                    continue
                (out / f"kline_sample_t{t}.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
                stats[t] = kline_type_stats(doc)
                data = doc.get("data") or []
                stats[t]["first"] = json.dumps(data[:1], ensure_ascii=False)[:200]
                stats[t]["last"] = json.dumps(data[-1:], ensure_ascii=False)[:200]
                time.sleep(1)
            ktype = pick_kline_type(stats)
            print(json.dumps({"kline_types": stats, "chosen": ktype}, ensure_ascii=False, indent=1), flush=True)
            if ktype is None:
                sys.exit("看不懂 K 线返回的格式：把上面这段发给 Claude（里面没有 key）。")
            tf.write_text(json.dumps({"type": ktype, "stats": stats}, ensure_ascii=False), encoding="utf-8")
        names = kline_all_names(cat)
        print(f"K 线类型 {ktype}，共 {len(names)} 件，约 {len(names) * 0.7 / 3600:.1f} 小时", flush=True)
        r = collect_kline(out, key, names, ktype, a.platform, interval=0.6, gz=True)
        if r["done"] >= r["total"]:
            (out / "KLINE_DONE.txt").write_text(time.strftime("%Y-%m-%d %H:%M:%S\n"))
        print(json.dumps(r, ensure_ascii=False))
        return
    print(json.dumps(collect(out, key, names, max_batches=a.max_batches), ensure_ascii=False))


if __name__ == "__main__":
    main()
