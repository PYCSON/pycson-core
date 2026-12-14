import json
from decimal import Decimal as D
from pathlib import Path

import pytest

from pycson_scan.catalog import load_catalog, CatSkin
from pycson_scan.prices import load_cspriceapi_latest, mock_pricebook
from pycson_scan.search import rep_float, quick_min_ev, Option, scan

ROOT = Path(__file__).resolve().parent.parent
CAT = load_catalog(ROOT / "data" / "bymykel_skins_376d8bd.json")
FEES = json.loads((ROOT / "fees.json").read_text(encoding="utf-8"))


def test_catalog_basic():
    assert len(CAT.skins) == 1447 and CAT.skipped["special_item"] == 670
    s = [x for x in CAT.skins if x.name == "AK-47 | Point Disarray"][0]
    assert s.tier == "Cla" and s.wears() == ["FN", "MW", "FT", "WW", "BS"]
    assert s.market_hash_name("FN", True) == "StatTrak™ AK-47 | Point Disarray (Factory New)"


def test_wears_respect_range():
    s = CatSkin("X", "Mil", "C", 0.06, 0.15, False, False)
    assert s.wears() == ["FN", "MW"]          # 0.15 itself is FT boundary but max == 0.15 is not reachable as FT? kept out
    s2 = CatSkin("Y", "Mil", "C", 0.0, 0.08, False, False)
    assert s2.wears() == ["FN", "MW"]


def test_rep_float_worst_in_band():
    s = CatSkin("X", "Mil", "C", 0.06, 0.80, False, False)
    assert rep_float(s, "FN") == pytest.approx(0.07 - 1e-7)
    assert rep_float(s, "BS") == 0.80
    t = CatSkin("Y", "Mil", "C", 0.10, 0.30, False, False)
    assert rep_float(t, "FN") is None


def test_parse_cspriceapi_shape(tmp_path):
    doc = {"timestamp": "2026-10-30T00:00:00Z", "items": {
        "AK-47 | Redline (Field-Tested)": {"market_hash_name": "AK-47 | Redline (Field-Tested)",
            "buff163": {"price": "138.80"}, "youpin": {"price_rmb": "142.00"}, "csfloat": {"price": "2466"},
            "c5game": {"price": "NaN"}}}}
    p = tmp_path / "p.json"; p.write_text(json.dumps(doc), encoding="utf-8")
    b = load_cspriceapi_latest(p)
    m = b.prices["AK-47 | Redline (Field-Tested)"]
    assert m == {"buff163": D("138.80"), "youpin": D("142.00"), "csfloat": D("24.66")} and not b.mock


def test_quick_matches_engine_on_mock():
    book = mock_pricebook(CAT, ("buff163",))
    res, stats = scan(CAT, book, "buff163", "buff163", FEES, D("0.05"), top_n=20, stattrak_modes=(False,), tiers=("Cla",))
    assert stats["stage1_evaluated"] > 0
    for r in res:
        assert r["status"] == "COMPLETE"
        assert float(r["bound"]) <= r["stage1"] + 1e-6   # engine conservative never above quick score
    assert res[0]["bound"] >= res[-1]["bound"]


def test_currency_mismatch_rejected():
    book = mock_pricebook(CAT, ("buff163", "steam"))
    with pytest.raises(ValueError):
        scan(CAT, book, "buff163", "steam", FEES, D("0.05"), top_n=1, stattrak_modes=(False,), tiers=("Cla",))


# ---------- v0.2 additions (2026-10-30 night): souvenir inputs, consumer isolation, cash-out, empty price file ----------
from pycson_scan.search import build_options, DEFAULT_TIERS
from pycson_scan import cli


def test_souvenir_mhn_and_exclusive():
    s = CatSkin("AWP | X", "Mil", "C", 0.0, 1.0, False, True)
    assert s.market_hash_name("FT", souvenir=True) == "Souvenir AWP | X (Field-Tested)"
    with pytest.raises(ValueError):
        s.market_hash_name("FT", stattrak=True, souvenir=True)


def test_souvenir_listing_used_when_cheaper_and_only_in_normal_mode():
    from pycson_scan.prices import PriceBook
    s = CatSkin("AWP | X", "Mil", "C", 0.0, 1.0, True, True)
    class Cat:  # minimal catalog stub
        def by_collection_tier(self): return {("C", "Mil"): [s]}
    book = PriceBook({s.market_hash_name("FT"): {"buff163": D("5")},
                      s.market_hash_name("FT", souvenir=True): {"buff163": D("3")},
                      s.market_hash_name("FT", stattrak=True): {"buff163": D("9")}}, "t", "x", False)
    opt = {o.wear: o for o in build_options(Cat(), book, "buff163", False)[("C", "Mil")]}
    assert opt["FT"].souvenir and opt["FT"].price == D("3")
    opt_ns = {o.wear: o for o in build_options(Cat(), book, "buff163", False, souvenir=False)[("C", "Mil")]}
    assert not opt_ns["FT"].souvenir and opt_ns["FT"].price == D("5")
    opt_st = {o.wear: o for o in build_options(Cat(), book, "buff163", True)[("C", "Mil")]}
    assert not opt_st["FT"].souvenir and opt_st["FT"].price == D("9")


def test_consumer_included_by_default():
    assert DEFAULT_TIERS[0] == "Con"   # consumer eligible (user-confirmed 2026-11-26)


def test_output_values_net_of_fees_withdrawal_haircut():
    from pycson_scan.search import output_values
    from pycson_scan.prices import PriceBook
    o = CatSkin("O | X", "Res", "C", 0.0, 1.0, False, False)
    mhn = o.market_hash_name("FT")
    book = PriceBook({mhn: {"buff163": D("100"), "youpin": D("98")}}, "t", "x", False,
                     bids={mhn: {"buff163": D("90")}}, sell_counts={mhn: {"buff163": 5, "youpin": 5}},
                     bid_counts={mhn: {"buff163": 2}})
    v, where = output_values([o], book, ["buff163", "youpin"], False, D("0.05"), FEES, "patient", 3)
    # buff: 100*(1-.015)*(1-.01)*.95 = 92.63925 ; youpin: 98*1*(1-.01)*.95 = 92.169
    assert v["O | X"]["FT"] == D("100") * D("0.985") * D("0.99") * D("0.95") and where[("O | X", "FT")] == "buff163"
    vi, _ = output_values([o], book, ["buff163", "youpin"], False, D("0"), FEES, "instant", 3)
    assert vi["O | X"]["FT"] == D("90") * D("0.985") * D("0.99")


def test_liquidity_filter_excludes_thin_listings():
    from pycson_scan.search import output_values
    from pycson_scan.prices import PriceBook
    o = CatSkin("O | X", "Res", "C", 0.0, 1.0, False, False)
    mhn = o.market_hash_name("FT")
    book = PriceBook({mhn: {"buff163": D("100")}}, "t", "x", False, sell_counts={mhn: {"buff163": 2}})
    v, _ = output_values([o], book, ["buff163"], False, D("0"), FEES, "patient", 3)
    assert v == {}
    v2, _ = output_values([o], book, ["buff163"], False, D("0"), FEES, "instant", 3)
    assert v2 == {}   # no bid at all


def test_multi_platform_buy_picks_lowest_all_in_cost():
    from pycson_scan.prices import PriceBook
    s = CatSkin("AWP | X", "Mil", "C", 0.0, 1.0, False, False)
    class Cat:
        def by_collection_tier(self): return {("C", "Mil"): [s]}
    mhn = s.market_hash_name("FT")
    book = PriceBook({mhn: {"buff163": D("10.0"), "youpin": D("10.1"), "c5game": D("10.05")}}, "t", "x", False)
    fees = json.loads(json.dumps(FEES)); fees["platforms"]["buff163"]["buyer_fee"] = "0.025"   # hypothetical
    o = {x.wear: x for x in build_options(Cat(), book, ["buff163", "youpin", "c5game"], False, fees=fees)[("C", "Mil")]}
    assert o["FT"].market == "c5game" and o["FT"].cost == D("10.05")


def test_steam_wallet_is_not_cash_and_currency_guard():
    book = mock_pricebook(CAT, ("buff163", "steam"))
    with pytest.raises(ValueError):
        scan(CAT, book, ["buff163"], ["steam"], FEES, D("0.05"), top_n=1, stattrak_modes=(False,), tiers=("Cla",))


def test_float_targets_text():
    from pycson_scan.search import float_targets, Option
    i = CatSkin("I | X", "Mil", "C", 0.10, 1.0, False, False)
    o = CatSkin("O | Y", "Res", "C", 0.0, 0.5, False, False)
    opt = Option(i, "FT", D("1"), 0.3799999, False, "buff163", D("1"))
    txt = float_targets([("C", opt, 10)], {"C": [o]})
    # all-FN needs avg normalized <= 0.14 -> input float <= 0.10 + 0.14*0.9 = 0.226
    assert "all-FN: I | X float <= 0.2260" in txt and "all-MW" in txt


def test_empty_price_file_gives_clear_error(tmp_path):
    p = tmp_path / "prices.json"; p.write_text('{"error":"Unauthorized"}', encoding="utf-8")
    with pytest.raises(SystemExit) as e:
        cli.main(["--prices", str(p), "--out", str(tmp_path / "o.csv")])
    assert "没有任何价格数据" in str(e.value) and "Unauthorized" in str(e.value)


def test_cli_mock_runs(tmp_path):
    out = tmp_path / "r.csv"
    summ = cli.main(["--mock", "--no-stattrak", "--top", "20", "--out", str(out)])
    assert summ["MOCK_DATA"] and "Con" in summ["tiers"] and out.exists()
    head = out.read_text(encoding="utf-8").splitlines()[0]
    assert "cash_ev_patient" in head and "float_targets" in head
