"""v0.5: float map + single-listing check; floatcraft normalized model."""
import json
from pathlib import Path

from pycson_scan.lookup import breakpoints, check
from pycson_scan.catalog import CatSkin

ROOT = Path(__file__).resolve().parent.parent


def test_breakpoints_include_wear_changes_and_one():
    o = CatSkin("Out | O", "Cov", "C", 0.0, 0.8, False, False)
    bps = breakpoints([o])
    assert 1.0 in bps and any(abs(b - (0.07 / 0.8 - 1e-4)) < 1e-9 for b in bps)


def test_check_picks_best_contract_and_verdict():
    rows = [{"st": False, "skin": "Gun | A", "collection": "C", "tier": "Cla", "A": 0.1, "min_float": 0.0,
             "max_float": 1.0, "fmax": 0.10, "band": "MW", "value": 50.0, "outputs": [["Out | O", "FN", 500.0]]},
            {"st": False, "skin": "Gun | A", "collection": "C", "tier": "Cla", "A": 1.0, "min_float": 0.0,
             "max_float": 1.0, "fmax": 1.0, "band": "BS", "value": 10.0, "outputs": [["Out | O", "BS", 100.0]]}]
    res, cands = check(rows, "gun | a", 0.08, 40.0, zh={"Gun | A": "枪 | 甲"})
    assert res["verdict"] == "值得买" and res["value_per_input"] == 50.0 and abs(res["max_price_for_roi"] - 43.48) < 0.01
    res, _ = check(rows, "枪 | 甲", 0.20, 40.0, zh={"Gun | A": "枪 | 甲"})
    assert res["verdict"] == "太贵" and res["value_per_input"] == 10.0
    res, _ = check(rows, "nothing", 0.2, 1.0)
    assert "error" in res


def test_zh_names_present():
    zh = json.loads((ROOT / "data" / "zh_names.json").read_text(encoding="utf-8"))
    assert zh.get("XM1014 | Incinegator") == "XM1014 | 焚烬之鳄"
