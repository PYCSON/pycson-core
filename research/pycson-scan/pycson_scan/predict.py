"""Predict one trade-up exactly (v0.7): for the verification contract.

    python3 -m pycson_scan.predict "双持贝瑞塔 | 瓜瓜:0.512" "双持贝瑞塔 | 瓜瓜:0.47" ... (10 inputs; 5 for knives are not covered)
    python3 -m pycson_scan.predict --st "AUG | 燕群:0.33" ...            # StatTrak contract
    python3 -m pycson_scan.predict --file my_ten.txt                      # one "name:float" per line

Names may be Chinese or English (as in data/zh_names.json), without the wear in brackets.
Model (CS2 since 2025-10-23): each input's position a = (float - min) / (max - min); A = average of the ten;
every possible output has float = out.min + A * (out.max - out.min); chance = (inputs of its collection / 10)
/ (outputs of that collection one tier up).

Do the contract in the game, then compare: the output you get must be one of the listed skins and its float must
equal the predicted float to about 6 decimals. If it does not, the float model is wrong and every float-based
result of this program is void - that is why this check comes before any real money.
With --steamdt it also prints today's realistic value of every outcome.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .catalog import TIERS, load_catalog
from .solver import pool_values, wear_at

ROOT = Path(__file__).resolve().parent.parent
WEAR_ZH = {"FN": "崭新", "MW": "略磨", "FT": "久经", "WW": "破损", "BS": "战痕"}


def resolve(name: str, catalog, zh: dict):
    """Chinese or English base name -> CatSkin (exact match first, then unique substring)."""
    name = name.strip()
    back = {v: k for k, v in zh.items()}
    by = {s.name: s for s in catalog.skins}
    if name in by:
        return by[name]
    if name in back and back[name] in by:
        return by[back[name]]
    norm = lambda x: x.replace(" ", "").replace("｜", "|").lower()
    hits = [s for s in catalog.skins if norm(name) in norm(s.name) or norm(name) in norm(zh.get(s.name, ""))]
    if len(hits) == 1:
        return hits[0]
    raise ValueError(f"找不到唯一匹配的皮肤：{name}（匹配到 {len(hits)} 个）")


def predict(inputs: list[tuple], catalog, stattrak: bool = False) -> dict:
    """inputs: [(CatSkin, float)] x 10 -> {"A", "outcomes": [{skin, p, float, wear}], "inputs": [...]}"""
    if len(inputs) != 10:
        raise ValueError(f"需要正好 10 件材料，现在是 {len(inputs)} 件")
    tiers = {s.tier for s, _ in inputs}
    if len(tiers) != 1:
        raise ValueError(f"10 件材料必须同一稀有度，现在有：{sorted(tiers)}")
    tier = tiers.pop()
    if tier not in TIERS[:-1]:
        raise ValueError("这个稀有度不能再往上炼（隐秘炼刀不在这个命令里）")
    nxt = TIERS[TIERS.index(tier) + 1]
    idx = catalog.by_collection_tier()
    pos, per_col = [], {}
    for s, f in inputs:
        if not (s.min_float - 1e-9 <= f <= s.max_float + 1e-9):
            raise ValueError(f"{s.name} 的磨损 {f} 不在它的范围 {s.min_float}–{s.max_float} 内")
        if stattrak and not s.stattrak:
            raise ValueError(f"{s.name} 没有 StatTrak 版本")
        pos.append((f - s.min_float) / (s.max_float - s.min_float))
        per_col[s.collection] = per_col.get(s.collection, 0) + 1
    A = sum(pos) / 10
    outs = []
    for col, k in per_col.items():
        pool = [o for o in idx.get((col, nxt), []) if o.stattrak or not stattrak]
        if not pool:
            raise ValueError(f"收藏品 {col} 没有更高一级的产物，这 {k} 件不能用")
        for o in pool:
            f = o.min_float + A * (o.max_float - o.min_float)
            outs.append({"skin": o.name, "collection": col, "p": k / 10 / len(pool), "float": f, "wear": wear_at(f)})
    return {"A": A, "tier": tier, "next_tier": nxt, "positions": pos,
            "outcomes": sorted(outs, key=lambda o: (-o["p"], o["skin"]))}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("items", nargs="*", help='"name:float"')
    ap.add_argument("--file", default=None)
    ap.add_argument("--st", action="store_true", help="StatTrak contract")
    ap.add_argument("--steamdt", default=None, help="snapshot folders, to value the outcomes")
    ap.add_argument("--cost", type=float, default=None, help="what the ten inputs cost you in total")
    ap.add_argument("--catalog", default=str(ROOT / "data" / "bymykel_skins_376d8bd.json"))
    ap.add_argument("--fees", default=str(ROOT / "fees.json"))
    ap.add_argument("--sell", default="buff163,youpin,c5game")
    a = ap.parse_args(argv)
    raw = list(a.items)
    if a.file:
        raw += [ln.strip() for ln in Path(a.file).expanduser().read_text(encoding="utf-8-sig").splitlines() if ln.strip()]
    cat = load_catalog(a.catalog)
    zh_p = ROOT / "data" / "zh_names.json"
    zh = json.loads(zh_p.read_text(encoding="utf-8")) if zh_p.exists() else {}
    try:
        inputs = []
        for x in raw:
            name, _, f = x.replace("：", ":").rpartition(":")
            inputs.append((resolve(name, cat, zh), float(f)))
        res = predict(inputs, cat, a.st)
    except ValueError as e:
        sys.exit(str(e))
    vals = {}
    if a.steamdt:
        from .steamdt import load_many
        book = load_many([d for d in a.steamdt.split(",") if d.strip()])
        fees = json.loads(Path(a.fees).read_text(encoding="utf-8"))
        idx = cat.by_collection_tier()
        for col in {o["collection"] for o in res["outcomes"]}:
            pool = [o for o in idx.get((col, res["next_tier"]), []) if o.stattrak or not a.st]
            vals.update(pool_values(pool, book, a.sell.split(","), a.st, fees, "real", 1))
    print(f"平均位置 A = {res['A']:.6f}（{'StatTrak ' if a.st else ''}{res['tier']} → {res['next_tier']}）")
    ev, known = 0.0, True
    for o in res["outcomes"]:
        v = vals.get(o["skin"], {}).get(o["wear"])
        known = known and v is not None
        ev += o["p"] * (v or 0.0)
        print(f"  {o['p'] * 100:5.1f}%  {zh.get(o['skin'], o['skin'])}  磨损 {o['float']:.6f}（{WEAR_ZH[o['wear']]}）"
              + (f"  现在值约 {v:.2f}" if v is not None else ""))
    if a.steamdt and known:
        print(f"期望价值 {ev:.2f}" + (f"，成本 {a.cost:.2f}，期望利润 {ev - a.cost:+.2f}" if a.cost is not None else ""))
    print("核对：炼出来的那一件，必须是上面其中一个，磨损要和预测值一致（到小数第 6 位左右）。")


if __name__ == "__main__":
    main()
