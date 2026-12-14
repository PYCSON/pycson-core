"""Price-independent structural map of TEN_TO_ONE trade-ups (catalog only).
For every (collection, input tier) and every input skin x wear band, take the WORST float inside that band
(cheapest listings tend to sit there), assume all 10 inputs are that item, and compute each output's wear
under both float models. Flags:
  LEVERAGE  : a cheap input band (FT/WW/BS) yields FN or MW for EVERY output under NORMALIZED
  MODEL_SPLIT: NORMALIZED and RAW give a different output wear for at least one output
"""
import csv, json, sys
from collections import Counter
sys.path.insert(0, sys.argv[1])
from pycson_scan.catalog import load_catalog, WEAR_BANDS
from pycson_scan.search import rep_float

ORDER = [w[0] for w in WEAR_BANDS]
def wear(x):
    for c, _lo, hi in WEAR_BANDS:
        if x < hi: return c
    return "BS"

cat = load_catalog(sys.argv[2])
idx = cat.by_collection_tier()
TIERS = ("Ind", "Mil", "Res", "Cla")
NXT = {"Ind": "Mil", "Mil": "Res", "Res": "Cla", "Cla": "Cov"}
rows = []
for (col, tier), skins in idx.items():
    if tier not in TIERS: continue
    pool = idx.get((col, NXT[tier]), [])
    if not pool: continue
    for s in skins:
        for w in s.wears():
            f = rep_float(s, w)
            if f is None: continue
            n = (f - s.min_float) / (s.max_float - s.min_float)
            outs_norm = [wear(o.min_float + n * (o.max_float - o.min_float)) for o in pool]
            outs_raw = [wear(o.min_float + f * (o.max_float - o.min_float)) for o in pool]
            worst_norm = max(outs_norm, key=ORDER.index)
            best_norm = min(outs_norm, key=ORDER.index)
            leverage = ORDER.index(w) >= ORDER.index("FT") and ORDER.index(worst_norm) <= ORDER.index("MW")
            rows.append({"collection": col, "input_tier": tier, "k_outputs": len(pool), "input_skin": s.name,
                         "input_wear": w, "input_range": f"{s.min_float:.2f}-{s.max_float:.2f}",
                         "worst_float_in_band": round(f, 4), "normalized": round(n, 4),
                         "outputs_norm": "/".join(outs_norm), "outputs_raw": "/".join(outs_raw),
                         "worst_output_norm": worst_norm, "best_output_norm": best_norm,
                         "LEVERAGE": leverage, "MODEL_SPLIT": outs_norm != outs_raw,
                         "wear_gain_steps": ORDER.index(w) - ORDER.index(worst_norm)})
rows.sort(key=lambda r: (-r["LEVERAGE"], -r["wear_gain_steps"], r["k_outputs"]))
with open("structural_map.csv", "w", newline="", encoding="utf-8") as fh:
    wr = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); wr.writeheader(); wr.writerows(rows)
lev = [r for r in rows if r["LEVERAGE"]]
summ = {"catalog_sha256": cat.source_sha256, "rows": len(rows),
        "leverage_rows": len(lev),
        "leverage_by_input_wear": Counter(r["input_wear"] for r in lev),
        "leverage_by_tier": Counter(r["input_tier"] for r in lev),
        "leverage_collections": len({r["collection"] for r in lev}),
        "model_split_rows": sum(r["MODEL_SPLIT"] for r in rows),
        "single_output_pools": len({(r["collection"], r["input_tier"]) for r in rows if r["k_outputs"] == 1}),
        "pools_total": len({(r["collection"], r["input_tier"]) for r in rows}),
        "top_leverage_examples": [{k: r[k] for k in ("collection", "input_tier", "input_skin", "input_wear", "input_range", "normalized", "outputs_norm", "outputs_raw", "k_outputs")} for r in lev[:15]]}
json.dump(summ, open("structural_summary.json", "w"), ensure_ascii=False, indent=1, default=dict)
print(json.dumps(summ, ensure_ascii=False, indent=1, default=dict)[:6000])
