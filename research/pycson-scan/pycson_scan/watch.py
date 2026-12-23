"""Round-the-clock watcher (v0.7 prototype): keep scanning, show signals the minute they appear.

    python3 -m pycson_scan.watch --base ~/pycson_prices/snap4,~/pycson_prices/snap4_refresh

SteamDT allows one batch call (100 names) per minute. The watcher spends that budget in a fixed rhythm:
  * HOT list  (default 300 names = 3 calls): the inputs and outputs of the best and the nearly-profitable contracts,
    refreshed again and again -> a change in those prices is seen within ~5 minutes;
  * SWEEP     (default 2 calls after every hot round): the whole universe in rotation -> everything is at most
    ~9 hours old, and new candidates enter the hot list by themselves.
After every hot round it solves again on (base snapshot + sweep + hot) and prints what CHANGED:
  强 / 中 / 弱 signals (thresholds are display settings, not pass/fail lines), new, stronger, weaker, gone.
Only successful refresh rounds publish new signals and update the paper ledger.
The hot list learns: names that keep showing up in good contracts earn weight (hits.json) and stay hot.

It reads prices only. It never buys or sells. Stop it with Ctrl+C (or `touch <dir>/STOP`); start it again any time.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import ledger as ledger_mod
from .catalog import load_catalog
from .solve import load_filters, run, to_records
from .solver import wear_at
from .steamdt import BATCH_SIZE, INTERVAL_S, _post, load_many, universe

ROOT = Path(__file__).resolve().parent.parent
STRONG = {"score": 1.0, "profit": 20.0}
MEDIUM = {"score": 0.5, "profit": 20.0}


def grade(rec: dict, strong=STRONG, medium=MEDIUM) -> str:
    if rec["profit"] <= 0:
        return "无"
    if rec["score"] >= strong["score"] and rec["profit"] >= strong["profit"]:
        return "强"
    if rec["score"] >= medium["score"] or rec["profit"] >= medium["profit"]:
        return "中"
    return "弱"


def names_of(rec: dict, by_name: dict) -> list[str]:
    """market_hash_names of every input and every possible output of a contract record."""
    out = []
    for i in rec["items"]:
        s = by_name.get(i["skin"])
        band = i.get("band") or wear_at(i["float"])
        if s is not None and band:
            out.append(s.market_hash_name(band, stattrak=rec["stattrak"], souvenir=i["souvenir"] and not rec["stattrak"]))
    for o in rec["outcomes"]:
        s = by_name.get(o["skin"])
        if s is not None:
            out.append(s.market_hash_name(o["wear"], stattrak=rec["stattrak"] and s.stattrak))
    return out


def pick_hot(recs: list[dict], by_name: dict, hits: dict, n: int) -> list[str]:
    """Rank names by the best contract they belong to (near-misses count: a contract at -3% is one price move
    away) plus a memory term for names that were in good contracts before."""
    w: dict[str, float] = {}
    for r in recs:
        base = r["score"] if r["profit"] > 0 else r["roi"]          # roi is negative for near-misses
        for nm in names_of(r, by_name):
            w[nm] = max(w.get(nm, -1e9), base)
    for nm, h in hits.items():
        w[nm] = w.get(nm, -0.5) + 0.2 * math.log1p(h)
    return [nm for nm, _ in sorted(w.items(), key=lambda t: (-t[1], t[0]))[:n]]


def _fetch(key, names, f: Path, opener, log: Path) -> str:
    try:
        doc = _post(key, names, opener=opener)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            return "auth"
        doc = {"success": False, "errorCode": f"HTTP{e.code}"}
    except Exception as e:      # network hiccup: keep the old file, try again next round
        doc = {"success": False, "errorCode": f"EXC:{type(e).__name__}"}
    if not doc.get("success"):
        with open(log, "a", encoding="utf-8") as lg:
            lg.write(f"{int(time.time())} {f.parent.parent.name}/{f.name}: {doc.get('errorCode')} {doc.get('errorMsg', '')}\n")
        return "error"
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps({"fetched_at": time.time(), "names": names, "response": doc}, ensure_ascii=False),
                   encoding="utf-8")
    tmp.replace(f)
    return "ok" if doc.get("data") else "error"


def diff(prev: dict, cur: dict) -> list[tuple[str, str, dict]]:
    """prev / cur: family -> record (with 'grade'). Events: 新 / 变强 / 变弱 / 利润变化 / 消失."""
    order = {"无": 0, "弱": 1, "中": 2, "强": 3}
    ev = []
    for fam, r in cur.items():
        p = prev.get(fam)
        if p is None:
            ev.append(("新", fam, r))
        elif order[r["grade"]] > order[p["grade"]]:
            ev.append(("变强", fam, r))
        elif order[r["grade"]] < order[p["grade"]]:
            ev.append(("变弱", fam, r))
        elif abs(r["profit"] - p["profit"]) > max(2.0, 0.2 * abs(p["profit"])):
            ev.append(("利润变化", fam, r))
    for fam, p in prev.items():
        if fam not in cur:
            ev.append(("消失", fam, p))
    return sorted(ev, key=lambda e: (-order[e[2]["grade"]], -e[2]["score"]))


def _line(kind: str, fam: str, r: dict, zh: dict) -> str:
    pre = next((x for x in ("ST ", "纪念品 ") if fam.startswith(x)), "")
    name = pre + zh.get(fam[len(pre):], fam[len(pre):])
    return (f"{time.strftime('%m-%d %H:%M')} [{r['grade']}] {kind:<4} {name}  利润 {r['profit']:+.1f}  成本 {r['cost']:.0f}  "
            f"回报 {r['roi'] * 100:.1f}%  评分 {r['score']:.2f}  赚钱概率 {r['p_win'] * 100:.0f}%  最坏 {r['worst']:+.0f}")


def board(cur: dict, first_seen: dict, zh: dict, info: dict) -> str:
    rows = sorted(cur.values(), key=lambda r: -r["score"])
    out = [f"PYCSON 实时看板  更新于 {time.strftime('%Y-%m-%d %H:%M:%S')}  第 {info['round']} 轮  "
           f"热点 {info['hot']} 个名字  全市场已轮到 {info['sweep_pos']}/{info['sweep_total']} 批",
           f"当前信号：强 {sum(r['grade'] == '强' for r in rows)}  中 {sum(r['grade'] == '中' for r in rows)}  "
           f"弱 {sum(r['grade'] == '弱' for r in rows)}", ""]
    if info.get("notice"):
        out.insert(1, info["notice"])
    for r in rows:
        fam = r["family"]
        mins = int((time.time() - first_seen.get(fam, time.time())) / 60)
        out.append(_line(f"已持续{mins}分", fam, r, zh)[12:])
        out.append("      材料：" + "；".join(f"{i['qty']}×{zh.get(i['skin'], i['skin'])} [{i['src']} {i['price']:.2f}]"
                                           for i in r["items"]))
    return "\n".join(out) + "\n"


def board_html(cur: dict, first_seen: dict, zh: dict, info: dict, events: list[str]) -> str:
    """The same board as a page that reloads itself every 30 seconds (open LIVE.html in a browser)."""
    import html
    esc = html.escape
    col = {"强": "#b3261e", "中": "#b26a00", "弱": "#5f6368"}
    rows = sorted(cur.values(), key=lambda r: -r["score"])
    tr = []
    for r in rows:
        fam = r["family"]
        pre = next((x for x in ("ST ", "纪念品 ") if fam.startswith(x)), "")
        name = pre + zh.get(fam[len(pre):], fam[len(pre):])
        mins = int((time.time() - first_seen.get(fam, time.time())) / 60)
        items = "；".join(f"{i['qty']}×{zh.get(i['skin'], i['skin'])} [{i['src']} {i['price']:.2f}]" for i in r["items"])
        outs = "；".join(f"{o['p'] * 100:.0f}% {zh.get(o['skin'], o['skin'])} {o['wear']} {o['value']:.0f}"
                        for o in sorted(r["outcomes"], key=lambda o: -o["p"])[:6])
        tr.append(f"<tr><td><b style='color:{col.get(r['grade'], '#000')}'>{r['grade']}</b></td><td>{esc(name)}</td>"
                  f"<td class=n>{r['profit']:+.1f}</td><td class=n>{r['cost']:.0f}</td><td class=n>{r['roi'] * 100:.1f}%</td>"
                  f"<td class=n>{r['score']:.2f}</td><td class=n>{r['p_win'] * 100:.0f}%</td><td class=n>{r['worst']:+.0f}</td>"
                  f"<td class=n>{mins} 分</td><td class=s>{esc(items)}<br><span class=o>{esc(outs)}</span></td></tr>")
    ev = "".join(f"<li>{esc(e)}</li>" for e in events[-30:][::-1])
    return f"""<!doctype html><html lang="zh"><head><meta charset="utf-8"><meta http-equiv="refresh" content="30">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>PYCSON 实时看板</title><style>
body{{font:14px/1.5 system-ui,"Microsoft YaHei",sans-serif;margin:16px;background:#fff;color:#202124}}
table{{border-collapse:collapse;width:100%}}th,td{{border-bottom:1px solid #e0e0e0;padding:6px 8px;text-align:left;vertical-align:top}}
th{{background:#f6f6f6;position:sticky;top:0}}.n{{text-align:right;white-space:nowrap}}.s{{font-size:12px}}.o{{color:#5f6368}}
ul{{font-size:12px;color:#3c4043}}@media (prefers-color-scheme:dark){{body{{background:#121212;color:#e8eaed}}th{{background:#1f1f1f}}
th,td{{border-color:#333}}.o,ul{{color:#9aa0a6}}}}</style></head><body>
<h2>PYCSON 实时看板</h2><p>更新于 {time.strftime('%Y-%m-%d %H:%M:%S')}　第 {info['round']} 轮　热点 {info['hot']} 个名字　
全市场已轮到 {info['sweep_pos']}/{info['sweep_total']} 批　当前信号：强 {sum(r['grade'] == '强' for r in rows)}　
中 {sum(r['grade'] == '中' for r in rows)}　弱 {sum(r['grade'] == '弱' for r in rows)}　（本页每 30 秒自动刷新；只读价格，不买不卖）</p>
{esc(info.get("notice", ""))}
<table><tr><th>档</th><th>主材料</th><th>期望利润</th><th>成本</th><th>回报</th><th>评分</th><th>赚钱概率</th><th>最坏</th><th>已持续</th>
<th>材料 / 产物</th></tr>{''.join(tr) or '<tr><td colspan=10>现在没有期望为正的合同</td></tr>'}</table>
<h3>最近的变化</h3><ul>{ev or '<li>还没有</li>'}</ul></body></html>"""


def watch(out: Path, key: str, base: list[str], catalog, fees: dict, buy, sell, hot_n: int = 300,
          sweep_per_round: int = 2, interval: float = INTERVAL_S, workers: int = 4, filters: dict | None = None,
          max_rounds: int | None = None, opener=urllib.request.urlopen, sleep=time.sleep, now=time.time,
          zh: dict | None = None, mirror: Path | None = None, ledger: Path | None = None, say=print,
          names: list[str] | None = None, stale_before: float | None = None) -> dict:
    """stale_before: batch files of an earlier run that are older than this time (the base snapshot's finish time)
    are deleted first - they would otherwise override the newer base prices."""
    zh = zh or {}
    out = Path(out)
    for d in ("hot/batches", "sweep/batches"):
        (out / d).mkdir(parents=True, exist_ok=True)
        if stale_before is not None:
            for f in (out / d).glob("*.json"):
                if f.stat().st_mtime < stale_before:
                    f.unlink()
    by_name = {s.name: s for s in catalog.skins}
    uni = names if names is not None else universe(catalog)
    sweep = [uni[i:i + BATCH_SIZE] for i in range(0, len(uni), BATCH_SIZE)]
    state_f, hits_f = out / "state.json", out / "hits.json"
    state = json.loads(state_f.read_text()) if state_f.exists() else {"sweep_pos": 0, "round": 0}
    hits = json.loads(hits_f.read_text(encoding="utf-8")) if hits_f.exists() else {}
    first_seen, prev, hot, calls, last_call, recent, failed = {}, {}, [], 0, [0.0], [], 0
    dirs = [d for d in base if d] + [str(out / "sweep"), str(out / "hot")]

    def pace():
        wait = interval - (now() - last_call[0])
        if wait > 0:
            sleep(wait)
        last_call[0] = now()

    def solve_now():
        have = [d for d in dirs if any((Path(d).expanduser() / "batches").glob("*.json"))]
        if not have:
            return []
        book = load_many(have)
        f = dict(filters or {})
        res, _info = run(catalog, book, buy, sell, fees, workers=workers, per_combo=1,
                         filters={**f, "min_profit": -1e9}, hurdles=(0.0,))
        recs = to_records(res, f"watch:{time.strftime('%Y-%m-%d %H:%M', time.localtime(now()))}")
        for r in recs:
            r["family"] = ledger_mod.family(r)
            r["grade"] = grade(r)
        return recs

    while max_rounds is None or state["round"] < max_rounds:
        if (out / "STOP").exists():
            say("看到 STOP 文件，停止。")
            break
        calls_before = calls
        refresh_errors = 0
        # 1) refresh the hot list (after the first solve; the first round only solves on what is on disk)
        for i in range(0, len(hot), BATCH_SIZE):
            pace()
            status = _fetch(key, hot[i:i + BATCH_SIZE], out / "hot" / "batches" / f"{i // BATCH_SIZE:05d}.json",
                            opener, out / "errors.log")
            refresh_errors += status == "error"
            if status == "auth":
                (out / "STOPPED_auth.txt").write_text("key rejected\n")
                return {"stopped": "auth", **state}
            calls += 1
        if hot:                                         # (right after a start the list is not known yet: keep the files)
            for f in sorted((out / "hot" / "batches").glob("*.json"))[math.ceil(len(hot) / BATCH_SIZE):]:
                f.unlink()                              # the hot list got shorter
        # 2) a few sweep batches
        for _ in range(sweep_per_round if sweep else 0):
            i = state["sweep_pos"] % len(sweep)
            pace()
            status = _fetch(key, sweep[i], out / "sweep" / "batches" / f"{i:05d}.json", opener, out / "errors.log")
            refresh_errors += status == "error"
            if status == "auth":
                (out / "STOPPED_auth.txt").write_text("key rejected\n")
                return {"stopped": "auth", **state}
            state["sweep_pos"] += 1
            calls += 1
        # 3) solve, compare, show, remember (a failing round is logged and skipped; five in a row stop the watcher)
        try:
            recs = solve_now()
            failed = 0
        except Exception as e:                           # noqa: BLE001
            failed += 1
            with open(out / "errors.log", "a", encoding="utf-8") as lg:
                lg.write(f"{int(time.time())} solve: {type(e).__name__} {str(e)[:300]}\n")
            say(f"{time.strftime('%m-%d %H:%M')} 这一轮求解出错（{type(e).__name__}），已记录，继续下一轮")
            if failed >= 5:
                (out / "STOPPED_errors.txt").write_text("5 rounds in a row failed - see errors.log\n")
                return {"stopped": "errors", **state}
            state["round"] += 1
            state_f.write_text(json.dumps(state))
            continue
        notice = ""
        if refresh_errors:
            notice = f"本轮 {refresh_errors} 批刷新失败，报价可能来自缓存。暂停发布新信号和写入纸面账本。"
        elif calls_before == calls:
            notice = "本轮未请求行情，仅回放本地快照。暂停发布新信号和写入纸面账本。"
        if notice:
            say(notice)
        cur = {}
        for r in sorted(recs, key=lambda r: -r["score"]):
            if r["profit"] > 0:
                cur.setdefault(r["family"], r)
        for fam in cur:
            first_seen.setdefault(fam, now())
        for fam in list(first_seen):
            if fam not in cur:
                first_seen.pop(fam)
        events = [] if notice else diff(prev, cur)
        for kind, fam, r in events:
            say(_line(kind, fam, r, zh))
        if events:
            with open(out / "events.log", "a", encoding="utf-8") as fh:
                fh.writelines(_line(k, f, r, zh) + "\n" for k, f, r in events)
        for r in cur.values():
            if not notice and r["grade"] in ("强", "中"):
                for nm in names_of(r, by_name):
                    hits[nm] = hits.get(nm, 0) + 1
        if ledger is not None and events:
            # a new family is written down once per 6 hours (a restart announces everything again);
            # a family that just got stronger is a different signal and is always written down
            fresh = [r for k, _f, r in events if k == "新"]
            up = [r for k, _f, r in events if k == "变强"]
            if fresh:
                ledger_mod.record(ledger, {"data_time": int(now()), "contracts": fresh}, note="watch")
            if up:
                ledger_mod.record(ledger, {"data_time": int(now()), "contracts": up}, note="watch 变强", min_gap_hours=0)
        if not notice:
            prev = cur
        hot = pick_hot(recs, by_name, hits, hot_n)
        state["round"] += 1
        info = {"round": state["round"], "hot": len(hot), "sweep_pos": state["sweep_pos"] % max(1, len(sweep)),
                "sweep_total": len(sweep), "notice": notice}
        txt = board(cur, first_seen, zh, info)
        (out / "LIVE.txt").write_text(txt, encoding="utf-8")
        recent += [_line(k, f, r, zh) for k, f, r in events]
        del recent[:-200]
        page = board_html(cur, first_seen, zh, info, recent)
        (out / "LIVE.html").write_text(page, encoding="utf-8")
        if mirror is not None:
            try:
                mirror.mkdir(parents=True, exist_ok=True)
                (mirror / "LIVE.txt").write_text(txt, encoding="utf-8-sig")
                (mirror / "LIVE.html").write_text(page, encoding="utf-8")
            except OSError:
                pass
        state_f.write_text(json.dumps(state))
        hits_f.write_text(json.dumps(hits, ensure_ascii=False), encoding="utf-8")
        if not hot and not sweep:
            break
    return {"calls": calls, "signals": len(prev), **state}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="", help="finished snapshot folders, comma-separated (the starting picture)")
    ap.add_argument("--out", default="~/pycson_prices/watch")
    ap.add_argument("--key-file", default="~/.steamdt_key")
    ap.add_argument("--hot", type=int, default=300, help="names refreshed every round (100 = one call = one minute)")
    ap.add_argument("--sweep-per-round", type=int, default=2)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--filters", default=None)
    ap.add_argument("--ledger", default=ledger_mod.DEFAULT_DIR)
    ap.add_argument("--mirror", default=None, help="also copy LIVE.txt here (e.g. a Windows folder)")
    ap.add_argument("--catalog", default=str(ROOT / "data" / "bymykel_skins_376d8bd.json"))
    ap.add_argument("--fees", default=str(ROOT / "fees.json"))
    ap.add_argument("--buy", default="buff163,youpin,c5game")
    ap.add_argument("--sell", default="buff163,youpin,c5game")
    ap.add_argument("--max-rounds", type=int, default=None)
    a = ap.parse_args(argv)
    kf = Path(a.key_file).expanduser()
    if not kf.exists():
        sys.exit(f"没有找到 key 文件 {kf}")
    zh_p = ROOT / "data" / "zh_names.json"
    zh = json.loads(zh_p.read_text(encoding="utf-8")) if zh_p.exists() else {}
    base = [d for d in a.base.split(",") if d.strip()]
    from .solve import data_time
    stale = data_time(base) if base else None
    try:
        res = watch(Path(a.out).expanduser(), kf.read_text().strip(), base,
                    load_catalog(a.catalog), json.loads(Path(a.fees).read_text(encoding="utf-8")),
                    a.buy.split(","), a.sell.split(","), hot_n=a.hot, sweep_per_round=a.sweep_per_round,
                    workers=a.workers, filters=load_filters(a.filters) if a.filters else None,
                    max_rounds=a.max_rounds, zh=zh, mirror=Path(a.mirror).expanduser() if a.mirror else None,
                    ledger=Path(a.ledger).expanduser(), stale_before=stale)
    except KeyboardInterrupt:
        res = {"stopped": "Ctrl+C"}
    print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
