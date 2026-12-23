"""Listing-level data: every sell listing of an item with its exact float and price (v0.7).

Why: the cheapest price of a wear band says nothing about the float you get, and trade-up outputs depend on the
float of each of the 10 inputs. This module pulls the individual listings of the items that matter and feeds them
to the global solver, which then answers "which 10 listings", not "which wear bands".

Two official sources (docs read 2026-11-29; neither has been called with a real key from here, so the first live
run is a test: the raw replies are kept on disk and `probe` prints one for checking):

  c5      C5GAME open platform, https://openapi.c5game.com, app-key from C5 user centre > API management,
          passed as ?app-key=... (no signature).
            POST /merchant/market/v2/item/stat/hash/name  {"appId":730,"marketHashNames":[...]}
                 -> data{<name>: {itemId, sellPrice, sellCount}}
            POST /merchant/market/v2/products/{itemId}    {"pageNum":1,"pageSize":N}
                 -> data{total, pages, list[{id, cnyPrice, price, marketHashName, assetInfo{wear, paintSeed}}]}
          A Chinese market the user already buys on; prices in CNY. Sort order and rate limits are not documented.
  csfloat CSFloat, https://csfloat.com/api/v1/listings, header "Authorization: <key>".
            GET ?market_hash_name=..&sort_by=lowest_price&limit=50[&max_float=..]&type=buy_now
                 -> [ {id, price (US cents), item{float_value, market_hash_name}} ]  (or {"data": [...]})
          USD market; converted with --usd-cny.

    python3 -m pycson_scan.listings probe --source c5 --name "AUG | Fleet Flock (Field-Tested)"
    python3 -m pycson_scan.listings collect --source c5 --targets ~/pycson_prices/targets.csv --out ~/pycson_prices/listings_c5
    python3 -m pycson_scan.listings progress --out ~/pycson_prices/listings_c5
    python3 -m pycson_scan.listings export --out ~/pycson_prices/listings_c5 --csv ~/pycson_prices/listings_c5.csv

Keys are read from ~/.c5_key or ~/.csfloat_key and never printed. Resumable: one file per item. Disk guard 200 MB.
This module only READS listings. It contains no buying call.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import warnings
from pathlib import Path

WEAR_BY_NAME = {"Factory New": "FN", "Minimal Wear": "MW", "Field-Tested": "FT", "Well-Worn": "WW",
                "Battle-Scarred": "BS"}
MIN_FREE = 200 * 1024 * 1024
C5_BASE = os.environ.get("PYCSON_C5_BASE", "https://openapi.c5game.com")     # the docs show http://; https is tried first
CSFLOAT_URL = "https://csfloat.com/api/v1/listings"
KEY_FILES = {"c5": "~/.c5_key", "csfloat": "~/.csfloat_key"}


def parse_name(market_hash_name: str) -> dict | None:
    """'StatTrak™ AUG | Fleet Flock (Field-Tested)' -> {skin, wear, stattrak, souvenir}"""
    n = market_hash_name.strip()
    st = n.startswith("StatTrak™ ")
    sv = n.startswith("Souvenir ")
    if st:
        n = n[len("StatTrak™ "):]
    elif sv:
        n = n[len("Souvenir "):]
    if not n.endswith(")") or " (" not in n:
        return None
    base, wear = n[:-1].rsplit(" (", 1)
    if wear not in WEAR_BY_NAME:
        return None
    return {"skin": base, "wear": WEAR_BY_NAME[wear], "stattrak": st, "souvenir": sv}


def _http(url: str, method: str = "GET", body: dict | None = None, headers: dict | None = None, timeout: int = 40,
          opener=urllib.request.urlopen) -> dict | list:
    req = urllib.request.Request(url, method=method, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "Accept": "application/json",
                                          "User-Agent": "pycson-listings/0.7", **(headers or {})})
    with opener(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


# ---------------------------------------------------------------------------------------------- C5GAME
# The lowest price / count / itemId by market hash name is documented under two paths (Chinese and English doc
# sites differ); both take the same body. The first that answers is used. Field names differ too:
# sellPrice / sellCount  vs  price / count  - both are read.
C5_STAT_PATHS = ("/merchant/market/v2/item/stat/hash/name", "/merchant/product/price/batch")


def c5_item_ids(key: str, names: list[str], opener=urllib.request.urlopen) -> dict:
    """market hash names (<= 100 per call) -> {name: {"itemId", "sellPrice", "sellCount"}}"""
    last = None
    for path in C5_STAT_PATHS:
        try:
            doc = _http(f"{C5_BASE}{path}?app-key={urllib.parse.quote(key)}", "POST",
                        {"appId": 730, "marketHashNames": names}, opener=opener)
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise
            last = e
            continue
        if not isinstance(doc, dict) or not doc.get("success"):
            last = RuntimeError(f"c5 stat {path}: {doc.get('errorCode') if isinstance(doc, dict) else '?'} "
                                f"{doc.get('errorMsg') if isinstance(doc, dict) else ''}")
            continue
        out = {}
        data = doc.get("data") or {}
        pairs = data.items() if isinstance(data, dict) else [(d.get("marketHashName"), d) for d in data
                                                              if isinstance(d, dict)]
        for name, d in pairs:            # documented as a map by name; a list of rows is accepted as well
            if name and isinstance(d, dict) and d.get("itemId"):
                price = d.get("sellPrice") if d.get("sellPrice") is not None else d.get("price")
                count = d.get("sellCount") if d.get("sellCount") is not None else d.get("count")
                out[name] = {"itemId": str(d["itemId"]), "sellPrice": price, "sellCount": count}
        return out
    raise last if last is not None else RuntimeError("c5 stat: no reply")


def c5_listings(key: str, item_id: str, limit: int = 60, page_size: int = 50, opener=urllib.request.urlopen,
                sleep=time.sleep, pause: float = 1.0) -> tuple[list[dict], dict]:
    """-> (listings [{id, float, price, name}], meta). Pages until `limit` listings or the last page."""
    out, page, meta = [], 1, {}
    while len(out) < limit:
        doc = _http(f"{C5_BASE}/merchant/market/v2/products/{item_id}?app-key={urllib.parse.quote(key)}", "POST",
                    {"pageNum": page, "pageSize": page_size}, opener=opener)
        if not doc.get("success"):
            raise RuntimeError(f"c5 products: {doc.get('errorCode')} {doc.get('errorMsg')}")
        data = doc.get("data") or {}
        meta = {"total": data.get("total"), "pages": data.get("pages")}
        rows = data.get("list") or []
        for r in rows:
            wear = (r.get("assetInfo") or {}).get("wear")
            price = r.get("cnyPrice") if r.get("cnyPrice") not in (None, 0) else r.get("price")
            try:
                f, p = float(wear), float(price)
            except (TypeError, ValueError):
                continue
            if p > 0 and 0 <= f <= 1:
                out.append({"id": str(r.get("id")), "float": f, "price": p, "name": r.get("marketHashName")})
        if not rows or page >= int(data.get("pages") or 1):
            break
        page += 1
        sleep(pause)
    return out[:limit], meta


# ---------------------------------------------------------------------------------------------- CSFloat
def csfloat_listings(key: str, name: str, limit: int = 50, max_float: float | None = None, usd_cny: float = 7.1,
                     opener=urllib.request.urlopen) -> tuple[list[dict], dict]:
    q = {"market_hash_name": name, "sort_by": "lowest_price", "limit": min(limit, 50), "type": "buy_now"}
    if max_float is not None:
        q["max_float"] = f"{max_float:.6f}"
    doc = _http(CSFLOAT_URL + "?" + urllib.parse.urlencode(q), headers={"Authorization": key}, opener=opener)
    rows = doc.get("data") if isinstance(doc, dict) else doc
    out = []
    for r in rows or []:
        it = r.get("item") or {}
        try:
            f, cents = float(it.get("float_value")), float(r.get("price"))
        except (TypeError, ValueError):
            continue
        if r.get("state") not in (None, "listed") or cents <= 0:
            continue
        out.append({"id": str(r.get("id")), "float": f, "price": round(cents / 100.0 * usd_cny, 2),
                    "name": it.get("market_hash_name") or name, "usd": cents / 100.0})
    return out, {"total": len(out)}


# ---------------------------------------------------------------------------------------------- collection
def _file_for(out: Path, name: str) -> Path:
    return out / "items" / (hashlib.sha1(name.encode()).hexdigest()[:16] + ".json")


def read_targets(path) -> list[str]:
    """CSV with a market_hash_name column (targets.py writes it), or a plain text file with one name per line."""
    p = Path(path).expanduser()
    text = p.read_text(encoding="utf-8-sig")
    if "market_hash_name" in text.splitlines()[0]:
        return [r["market_hash_name"].strip() for r in csv.DictReader(text.splitlines()) if r.get("market_hash_name")]
    return [ln.strip() for ln in text.splitlines() if ln.strip()]


def collect(out: Path, key: str, names: list[str], source: str = "c5", limit: int = 60, pause: float = 1.0,
            usd_cny: float = 7.1, max_age_s: float | None = None, opener=urllib.request.urlopen, sleep=time.sleep,
            now=time.time) -> dict:
    """Resumable. An item file younger than max_age_s is kept (None = keep any existing file)."""
    (out / "items").mkdir(parents=True, exist_ok=True)
    names = [n for n in dict.fromkeys(names) if parse_name(n)]
    (out / "names.json").write_text(json.dumps(names, ensure_ascii=False), encoding="utf-8")
    todo = []
    for n in names:
        f = _file_for(out, n)
        if f.exists() and (max_age_s is None or now() - f.stat().st_mtime < max_age_s):
            continue
        todo.append(n)
    done, errors, ids = len(names) - len(todo), 0, {}
    if source == "c5":
        for i in range(0, len(todo), 100):
            try:
                ids.update(c5_item_ids(key, todo[i:i + 100], opener=opener))
            except Exception as e:                       # noqa: BLE001 - logged, the items stay undone
                errors += 1
                _log(out, f"stat batch {i}: {type(e).__name__} {str(e).replace(key, '<key>')}")
            sleep(pause)
    streak = 0                                           # consecutive failures: stop instead of burning through the list
    for n in todo:
        if shutil.disk_usage(out).free < MIN_FREE:
            (out / "STOPPED_disk_guard.txt").write_text("free disk < 200 MB\n")
            break
        if streak >= 10:
            (out / "STOPPED_errors.txt").write_text("10 requests in a row failed - see errors.log\n")
            break
        try:
            if source == "c5":
                if n not in ids:
                    rows, meta = [], {"total": 0, "note": "not on sale / unknown to C5"}
                else:
                    rows, meta = c5_listings(key, ids[n]["itemId"], limit, opener=opener, sleep=sleep, pause=pause)
                    meta.update(ids[n])
            else:
                rows, meta = csfloat_listings(key, n, limit, usd_cny=usd_cny, opener=opener)
        except urllib.error.HTTPError as e:
            errors += 1
            streak += 1
            _log(out, f"{n}: HTTP {e.code}")
            if e.code in (401, 403):
                (out / "STOPPED_auth.txt").write_text(f"HTTP {e.code}: key rejected\n")
                break
            sleep(pause * 10)
            continue
        except Exception as e:                           # noqa: BLE001
            errors += 1
            streak += 1
            _log(out, f"{n}: {type(e).__name__} {str(e).replace(key, '<key>')}")
            sleep(pause * 5)
            continue
        streak = 0
        f = _file_for(out, n)
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps({"name": n, "source": source, "fetched_at": int(now()), "meta": meta,
                                   "listings": rows}, ensure_ascii=False), encoding="utf-8")
        tmp.replace(f)
        done += 1
        sleep(pause)
    if done >= len(names):
        (out / "LISTINGS_DONE.txt").write_text(time.strftime("%Y-%m-%d %H:%M:%S\n"))
    return {"done": done, "total": len(names), "errors": errors}


def _log(out: Path, msg: str) -> None:
    with open(out / "errors.log", "a", encoding="utf-8") as fh:
        fh.write(f"{int(time.time())} {msg}\n")


COVERS = {"c5": "c5game"}     # these listings replace the band quote of that market in the solver


def _evidence_rank(row: dict) -> tuple:
    """Prefer coverage evidence, then the most recent copy of identical terms."""
    covers = row.get("covers")
    return covers == "*", bool(covers), row.get("fetched_at") or 0


def unique_listings(rows: list[dict]) -> list[dict]:
    """One unit per collector platform and listing ID. Manual CSV labels are not identifiers."""
    result = []
    positions = {}
    for row in rows:
        market, sep, ident = (row.get("src") or "").partition("#")
        market, ident = market.strip().lower(), ident.strip()
        if not sep or market not in KEY_FILES:
            result.append(row)
            continue
        if ident.lower() in ("", "none", "null"):
            warnings.warn(f"{market}: missing listing ID, skipping row", stacklevel=2)
            continue
        src = f"{market}#{ident}"
        if src not in positions:
            positions[src] = len(result)
            result.append(row if row["src"] == src else dict(row, src=src))
            continue
        prev = result[positions[src]]
        if (prev["skin"] != row["skin"] or float(prev["float"]) != float(row["float"])
                or float(prev["price"]) != float(row["price"])
                or any(bool(prev.get(k)) != bool(row.get(k)) for k in ("stattrak", "souvenir"))):
            raise ValueError(f"conflicting listing {src}: check snapshot and CSV inputs")
        # A CSV export has no market coverage or timestamp. Keep the collector's evidence.
        if _evidence_rank(row) > _evidence_rank(prev):
            result[positions[src]] = dict(row, src=src)
    return result


def load(out: Path, max_age_s: float | None = None, now=time.time) -> list[dict]:
    """All stored listings in the solver's format: {skin, float, price, stattrak, souvenir, src}."""
    res = []
    d = Path(out) / "items"
    for f in sorted(d.glob("*.json")) if d.exists() else []:
        doc = json.loads(f.read_text(encoding="utf-8"))
        if max_age_s is not None and now() - doc.get("fetched_at", 0) > max_age_s:
            continue
        p = parse_name(doc["name"])
        if not p:
            continue
        source = (doc.get("source") or "").strip().lower()
        if source not in KEY_FILES:
            warnings.warn("unknown listing platform, skipping snapshot", stacklevel=2)
            continue
        rows = unique_listings([
            {"skin": p["skin"], "float": r["float"], "price": r["price"], "stattrak": p["stattrak"],
             "souvenir": p["souvenir"], "src": f"{source}#{r.get('id')}", "fetched_at": doc.get("fetched_at")}
            for r in doc.get("listings") or []
        ])
        # "covers": these listings replace the band quote of that market in the solver - but only when the fetched
        # list really contains the cheapest listing (C5's sort order is undocumented): everything on sale was
        # fetched, or the cheapest fetched price matches the quoted floor.
        meta, covers = doc.get("meta") or {}, None
        if rows and source in COVERS:
            lo = min(r["price"] for r in rows)
            try:
                floor_ok = lo <= float(meta.get("sellPrice")) * 1.005
            except (TypeError, ValueError):
                floor_ok = False
            if floor_ok or (isinstance(meta.get("total"), int) and meta["total"] <= len(rows)):
                covers = COVERS[source]
        res.extend(dict(row, covers=covers) for row in rows)
    return unique_listings(res)


def export_csv(out: Path, path: Path) -> int:
    rows = load(out)
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["skin", "float", "price", "stattrak", "souvenir", "src"])
        for r in rows:
            w.writerow([r["skin"], r["float"], r["price"], int(r["stattrak"]), int(r["souvenir"]),
                        r["src"]])
    return len(rows)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["probe", "collect", "progress", "export"])
    ap.add_argument("--source", choices=["c5", "csfloat"], default="c5")
    ap.add_argument("--name", help="probe: one market hash name")
    ap.add_argument("--targets", help="collect: CSV with a market_hash_name column, or one name per line")
    ap.add_argument("--out", default=str(Path.home() / "pycson_prices" / "listings"))
    ap.add_argument("--csv")
    ap.add_argument("--limit", type=int, default=60, help="listings kept per item")
    ap.add_argument("--pause", type=float, default=1.0, help="seconds between requests")
    ap.add_argument("--usd-cny", type=float, default=7.1)
    ap.add_argument("--max-age-hours", type=float, default=None, help="collect: refetch items older than this")
    ap.add_argument("--key-file")
    a = ap.parse_args(argv)
    out = Path(a.out).expanduser()
    if a.cmd == "progress":
        names = json.loads((out / "names.json").read_text(encoding="utf-8")) if (out / "names.json").exists() else []
        got = len(list((out / "items").glob("*.json"))) if (out / "items").exists() else 0
        flags = " ".join(p.name for p in out.glob("*.txt")) if out.exists() else ""
        print(f"逐件挂单 完成 {got}/{len(names)} ({got * 100 // max(len(names), 1)}%)  {flags}")
        return
    if a.cmd == "export":
        if not a.csv:
            sys.exit("export 需要 --csv")
        print(json.dumps({"listings": export_csv(out, Path(a.csv).expanduser()), "csv": a.csv}, ensure_ascii=False))
        return
    kf = Path(a.key_file or KEY_FILES[a.source]).expanduser()
    key = kf.read_text(encoding="utf-8").strip() if kf.exists() else ""
    if not key:
        sys.exit(f"key 文件不存在或是空的：{kf}")
    if a.cmd == "probe":
        if not a.name:
            sys.exit("probe 需要 --name")
        try:
            if a.source == "c5":
                ids = c5_item_ids(key, [a.name])
                print(json.dumps({"stat": ids}, ensure_ascii=False))
                if a.name not in ids:
                    sys.exit("C5 没有返回这个物品的 itemId：把上面这行发给 Claude（里面没有 key）。")
                rows, meta = c5_listings(key, ids[a.name]["itemId"], a.limit, pause=a.pause)
            else:
                rows, meta = csfloat_listings(key, a.name, a.limit, usd_cny=a.usd_cny)
        except urllib.error.HTTPError as e:
            sys.exit(f"HTTP {e.code}：{e.read()[:300].decode('utf-8', 'replace')}")
        except Exception as e:           # noqa: BLE001 - a probe reports whatever went wrong, without the key
            sys.exit(f"{type(e).__name__}：{str(e).replace(key, '<key>')[:400]}")
        if not rows:                     # show the raw reply so the field names can be checked
            try:
                if a.source == "c5":
                    raw = _http(f"{C5_BASE}/merchant/market/v2/products/{ids[a.name]['itemId']}?app-key="
                                f"{urllib.parse.quote(key)}", "POST", {"pageNum": 1, "pageSize": 5})
                else:
                    raw = _http(CSFLOAT_URL + "?" + urllib.parse.urlencode({"market_hash_name": a.name, "limit": 3}),
                                headers={"Authorization": key})
                print("没有解析出挂单，原始返回（前 1200 字，不含 key）：")
                print(json.dumps(raw, ensure_ascii=False)[:1200])
            except Exception as e:       # noqa: BLE001
                print(f"再取原始返回时出错：{type(e).__name__}")
        prices = [r["price"] for r in rows]
        print(json.dumps({"meta": meta, "listings": len(rows), "price_sorted_ascending": prices == sorted(prices),
                          "first_10": rows[:10]}, ensure_ascii=False, indent=1))
        return
    if not a.targets:
        sys.exit("collect 需要 --targets")
    r = collect(out, key, read_targets(a.targets), a.source, a.limit, a.pause, a.usd_cny,
                None if a.max_age_hours is None else a.max_age_hours * 3600)
    print(json.dumps(r, ensure_ascii=False))


if __name__ == "__main__":
    main()
