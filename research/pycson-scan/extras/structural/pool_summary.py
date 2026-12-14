"""Per pool (collection, input tier): float targets for 卡磨 and wear-insensitivity (catalog only, NORMALIZED model,
RAW shown for comparison). For each output wear threshold t in {0.07, 0.15, 0.38, 0.45} the required average
normalized input value so that EVERY output lands below t is  a(t) = min_o (t - o.min)/(o.max - o.min)  (if o.min < t).
"""
import csv, json, sys
sys.path.insert(0, sys.argv[1])
from pycson_scan.catalog import load_catalog
cat = load_catalog(sys.argv[2]); idx = cat.by_collection_tier()
NXT = {"Ind": "Mil", "Mil": "Res", "Res": "Cla", "Cla": "Cov"}
TH = {"FN": 0.07, "MW": 0.15, "FT": 0.38, "WW": 0.45}
rows = []
for (col, tier), skins in idx.items():
    if tier not in NXT: continue
    pool = idx.get((col, NXT[tier]), [])
    if not pool: continue
    best_possible = {}
    need = {}
    for wname, t in TH.items():
        vals = []
        for o in pool:
            if o.min_float >= t: vals.append(None)
            elif o.max_float < t: vals.append(1.0)
            else: vals.append((t - o.min_float) / (o.max_float - o.min_float))
        need[wname] = None if any(v is None for v in vals) else round(min(vals), 4)
    # input side: for each input skin, the normalized value of the worst float in each band
    inputs = []
    for s in skins:
        for w in s.wears():
            lo, hi = {"FN": (0, .07), "MW": (.07, .15), "FT": (.15, .38), "WW": (.38, .45), "BS": (.45, 1)}[w]
            top = s.max_float if w == "BS" else min(hi - 1e-7, s.max_float)
            inputs.append((s.name, w, round((top - s.min_float) / (s.max_float - s.min_float), 4)))
    def cheapest_band_for(target):
        a = need.get(target)
        if a is None: return ""
        ok = [(n, w, name) for name, w, n in inputs if n <= a]
        order = ["BS", "WW", "FT", "MW", "FN"]
        ok.sort(key=lambda x: order.index(x[1]))   # worst (usually cheapest) wear first
        return f"{ok[0][2]} {ok[0][1]} (n<={ok[0][0]})" if ok else "needs float-picked inputs (no whole band fits)"
    rows.append({"collection": col, "input_tier": tier, "k_outputs": len(pool),
                 "outputs": " | ".join(f"{o.name} [{o.min_float:.2f}-{o.max_float:.2f}]" for o in pool),
                 "need_avg_norm_all_FN": need["FN"], "need_avg_norm_all_MW_or_better": need["MW"],
                 "need_avg_norm_all_FT_or_better": need["FT"],
                 "worst_band_still_all_FN": cheapest_band_for("FN"),
                 "worst_band_still_all_MW+": cheapest_band_for("MW"),
                 "all_outputs_capped_below_FT": all(o.max_float <= 0.38 for o in pool)})
rows.sort(key=lambda r: (r["input_tier"], r["collection"]))
with open("pool_summary.csv", "w", newline="", encoding="utf-8") as fh:
    wr = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); wr.writeheader(); wr.writerows(rows)
fn_any = [r for r in rows if r["need_avg_norm_all_FN"] is not None]
easy_fn = [r for r in fn_any if r["worst_band_still_all_FN"] and not r["worst_band_still_all_FN"].startswith("needs")]
print(json.dumps({"pools": len(rows), "pools_where_all_outputs_can_be_FN": len(fn_any),
                  "pools_all_FN_reachable_with_a_whole_cheap_band": len(easy_fn),
                  "examples": [(r["collection"], r["input_tier"], r["need_avg_norm_all_FN"], r["worst_band_still_all_FN"]) for r in easy_fn[:12]],
                  "capped_pools": sum(r["all_outputs_capped_below_FT"] for r in rows)}, ensure_ascii=False, indent=1))
