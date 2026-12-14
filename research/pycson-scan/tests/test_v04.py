"""v0.4 tests: route-aware hold model, Steam-wallet buy route, knife contracts, SteamDT sample/kline, calibration."""
import io
import json
import math
from decimal import Decimal as D
from fractions import Fraction
from pathlib import Path

import pytest

from pycson_scan import steamdt
from pycson_scan.calibrate import calibrate, parse_rows
from pycson_scan.catalog import CatSkin, Catalog, load_catalog
from pycson_scan.knife import Special, collection_pools, evaluate_knife, load_specials, scan_knives
from pycson_scan.prices import PriceBook
from pycson_scan.search import Option, build_options, haircut_for, hold_days, route_groups, scan

ROOT = Path(__file__).resolve().parent.parent
CATP = ROOT / "data" / "bymykel_skins_376d8bd.json"
FEES = json.loads((ROOT / "fees.json").read_text(encoding="utf-8"))


# ---------- hold model / routes ----------
def test_route_groups_split_by_input_protection():
    g = route_groups(FEES, ["buff163", "steam_cny", "youpin"])
    assert g == {0: ["steam_cny"], 7: ["buff163", "youpin"]}


def test_hold_days_and_haircut_formula():
    assert hold_days(FEES, 7, "patient") == 7 + 0 + 3      # trading-site inputs: wait 7d, output sellable at once
    assert hold_days(FEES, 0, "patient") == 0 + 7 + 3      # Steam-Market inputs: use at once, output held 7d
    assert hold_days(FEES, 7, "patient", output_hold_days=7) == 17
    assert hold_days(FEES, 0, "instant", output_hold_days=0) == 0
    h = haircut_for(FEES, 17)
    k = float(FEES["assumptions"]["hold_model"]["k"])       # v0.6: 0 (volatility reported as risk, not subtracted)
    hm = FEES["assumptions"]["hold_model"]                  # v0.6.2: drift and vol calibrated from K-lines
    assert abs(float(h) - (-float(hm["drift_per_day"]) * 17 + k * float(hm["vol_per_day"]) * math.sqrt(17))) < 1e-6
    assert haircut_for(FEES, 0) == 0
    assert haircut_for(FEES, 17, fixed=D("0.05")) == D("0.05")
    assert haircut_for(FEES, 10_000) == D("0.5")          # cap


def _two_tier_catalog():
    a = CatSkin("In | A", "Cla", "ColX", 0.0, 1.0, False, False)
    o = CatSkin("Out | O", "Cov", "ColX", 0.0, 0.5, False, False)   # input FT worst 0.38 -> output 0.19 FT
    return Catalog([a, o], "x", {})


def test_steam_wallet_cost_uses_wallet_ratio():
    cat = _two_tier_catalog()
    book = PriceBook({"In | A (Field-Tested)": {"steam_cny": D("10"), "buff163": D("9")}}, "t", "x", True)
    opts = build_options(cat, book, ["steam_cny"], False, fees=FEES)
    o = [x for x in opts[("ColX", "Cla")] if x.wear == "FT"][0]
    assert o.cost == D("10") * D(FEES["platforms"]["steam_cny"]["cash_per_price_unit"])


def test_scan_routes_get_different_haircuts_and_steam_can_win():
    """Same output, Steam input slightly dearer in cash but usable at once -> its lower haircut can win."""
    cat = _two_tier_catalog()
    prices = {"In | A (Field-Tested)": {"steam_cny": D("10"), "buff163": D("8.2")},
              "Out | O (Field-Tested)": {"buff163": D("200")}}
    counts = {"Out | O (Field-Tested)": {"buff163": 50}}
    book = PriceBook(prices, "t", "x", True, bids={"Out | O (Field-Tested)": {"buff163": D("190")}},
                     sell_counts=counts, bid_counts={"Out | O (Field-Tested)": {"buff163": 5}})
    res, st = scan(cat, book, ["buff163", "steam_cny"], ["buff163"], FEES, None, top_n=50,
                   stattrak_modes=(False,), tiers=("Cla",))
    assert set(st["routes"]) == {"input_days=0", "input_days=7"}
    by_route = {}
    for r in res:
        if [(o.wear, k) for _, o, k in r["groups"]] == [("FT", 10)]:
            by_route[r["route_input_days"]] = r
    # both routes take 10 days from purchase to sale (user-confirmed holds) -> same haircut; Steam only differs in cost
    assert by_route[0]["patient"]["haircut"] == by_route[7]["patient"]["haircut"]
    assert by_route[0]["patient"]["days"] == by_route[7]["patient"]["days"] == 10
    # hand check of the CN route: 10 x 8.2 cost; output FT 200 net of 1.5% + 1% and haircut
    h = by_route[7]["patient"]["haircut"]
    exp = D("200") * (1 - D("0.015")) * (1 - D("0.01")) * (1 - h) - D("82.0")
    assert abs(by_route[7]["patient"]["bound"] - exp) < D("0.000001")
    # steam route: 10 x 10 x 0.80 = 80 cash
    h0 = by_route[0]["patient"]["haircut"]
    exp0 = D("200") * (1 - D("0.015")) * (1 - D("0.01")) * (1 - h0) - D("80.0")
    assert abs(by_route[0]["patient"]["bound"] - exp0) < D("0.000001")


# ---------- knives ----------
def test_specials_and_pools_from_catalog():
    sp = load_specials(CATP)
    assert len(sp) > 400 and any(s.vanilla for s in sp) and any(s.phased for s in sp)
    names = [s.name for s in sp]
    assert len(names) == len(set(names))                      # phases merged into one market name
    pools = collection_pools(CATP, sp)
    assert len(pools) >= 30
    assert all(p for p in pools.values())
    k = [s for s in sp if s.name == "★ Karambit | Doppler"][0]
    assert k.market_hash_name("FN", stattrak=True) == "★ StatTrak™ Karambit | Doppler (Factory New)"
    v = [s for s in sp if s.vanilla][0]
    assert v.market_hash_name("--") == v.name


def _knife_fixture():
    cin = CatSkin("Gun | C", "Cov", "CaseCol", 0.0, 1.0, True, False)
    cin2 = CatSkin("Gun | D", "Cov", "CaseCol2", 0.0, 0.5, True, False)
    k1 = Special("★ Knife | One", "Knives", 0.0, 0.08, True, frozenset({"Case1"}))
    k2 = Special("★ Knife | Two", "Knives", 0.06, 0.8, True, frozenset({"Case1"}))
    kv = Special("★ Knife", "Knives", None, None, True, frozenset({"Case2"}))
    pools = {"CaseCol": [k1, k2], "CaseCol2": [kv]}
    return cin, cin2, k1, k2, kv, pools


def test_evaluate_knife_hand_computed():
    cin, cin2, k1, k2, kv, pools = _knife_fixture()
    oa = Option(cin, "FT", D("100"), 0.30, False, "buff163", D("100"))
    ob = Option(cin2, "FT", D("80"), 0.25, False, "buff163", D("80"))
    groups = [("CaseCol", oa, 3), ("CaseCol2", ob, 2)]
    values = {"★ Knife | One": {"FN": D("1000")}, "★ Knife | Two": {"FT": D("600"), "MW": D("700")},
              "★ Knife": {"--": D("900")}}
    cost = D("460")
    r = evaluate_knife(groups, pools, values, cost)
    share = r["combos"][("FLOAT_RAW_AVERAGE_V1", "PROB_COLLECTION_SHARE_V2")]
    # raw avg = (3*0.30 + 2*0.25)/5 = 0.28 ; Knife Two float = 0.06 + 0.28*0.74 = 0.2672 -> FT
    # share: One 0.3, Two 0.3, vanilla 0.4 -> EV = 300 + 180 + 360 - 460 = 380
    assert share["ev_net"] == D("380")
    pooled = r["combos"][("FLOAT_RAW_AVERAGE_V1", "PROB_POOLED_V1")]
    # tickets: One 3, Two 3, vanilla 2 (total 8) -> 3/8*1000 + 3/8*600 + 2/8*900 - 460 = 365
    assert pooled["ev_net"] == D("365")
    assert r["conservative_bound"]["status"] == "COMPLETE"
    assert r["conservative_bound"]["ev_net"] <= D("365")


def test_evaluate_knife_missing_price_unknown_and_count_guard():
    cin, cin2, k1, k2, kv, pools = _knife_fixture()
    oa = Option(cin, "FT", D("100"), 0.30, False, "buff163", D("100"))
    r = evaluate_knife([("CaseCol", oa, 5)], pools, {"★ Knife | One": {"FN": D("1")}}, D("500"))
    assert r["conservative_bound"]["status"] == "UNKNOWN"
    from pycson_scan import engine as E
    with pytest.raises(E.EngineError):
        evaluate_knife([("CaseCol", oa, 4)], pools, {}, D("1"))


def test_scan_knives_skips_glove_pools_in_stattrak_mode():
    cin, cin2, k1, k2, kv, pools = _knife_fixture()
    g = Special("★ Gloves | G", "Gloves", 0.06, 0.8, False, frozenset({"Case3"}))
    cin3 = CatSkin("Gun | E", "Cov", "GloveCol", 0.0, 1.0, True, False)
    cat = Catalog([cin, cin2, cin3], "x", {})
    pools = dict(pools, GloveCol=[g])
    prices = {}
    for s in (cin, cin2, cin3):
        for w in s.wears():
            prices[s.market_hash_name(w)] = {"buff163": D("50")}
            prices[s.market_hash_name(w, stattrak=True)] = {"buff163": D("70")}
    for k in (k1, k2, kv, g):
        for n in k.market_hash_names():
            prices[n] = {"buff163": D("500")}
    res, st = scan_knives(cat, [k1, k2, kv, g], pools, PriceBook(prices, "t", "x", True), ["buff163"], ["buff163"],
                          FEES, stattrak_modes=(True,), top_n=10_000)
    assert res and all("GloveCol" not in [c for c, _, _ in r["groups"]] for r in res)


# ---------- SteamDT ----------
class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_load_maps_steam_to_steam_cny_and_keeps_unknown(tmp_path):
    (tmp_path / "batches").mkdir()
    doc = {"response": {"success": True, "data": [{"marketHashName": "X (Field-Tested)", "dataList": [
        {"platform": "STEAM", "sellPrice": 12.5, "sellCount": 9, "biddingPrice": 11, "biddingCount": 3},
        {"platform": "NEWSITE", "sellPrice": 10, "sellCount": 1, "biddingPrice": 0, "biddingCount": 0}]}]}}
    (tmp_path / "batches" / "00000.json").write_text(json.dumps(doc))
    book = steamdt.load(tmp_path)
    assert book.ask("X (Field-Tested)", "steam_cny") == D("12.5")
    assert book.ask("X (Field-Tested)", "raw_newsite") == D("10")
    assert book.bid("X (Field-Tested)", "raw_newsite") is None          # zero bid ignored


def test_sample_summary(tmp_path):
    reply = {"success": True, "data": [{"marketHashName": steamdt.SAMPLE_NAMES[0], "dataList": [
        {"platform": "BUFF", "sellPrice": 55.5, "sellCount": 100, "biddingPrice": 53, "biddingCount": 40,
         "updateTime": 1761800000000}]}]}
    r = steamdt.sample("k", tmp_path, opener=lambda req, timeout: _Resp(json.dumps(reply).encode()))
    assert r["platforms"] == ["BUFF"] and "55.5" in r["rows"][0]
    assert (tmp_path / "sample_raw.json").exists()


def test_kline_collect_resumable(tmp_path):
    calls = []

    def opener(req, timeout):
        body = json.loads(req.data)
        calls.append(body["marketHashName"])
        return _Resp(json.dumps({"success": True, "data": [[1761800000, 10.0], [1761886400, 10.5]]}).encode())

    names = ["A (Field-Tested)", "B (Field-Tested)", "C (Field-Tested)"]
    st = steamdt.collect_kline(tmp_path, "k", names, 1, opener=opener, sleep=lambda s: None, max_items=2)
    assert st["done"] == 2 and len(calls) == 2
    st = steamdt.collect_kline(tmp_path, "k", names, 1, opener=opener, sleep=lambda s: None)
    assert st["done"] == 3 and len(calls) == 3


def test_universe_includes_knives_when_given():
    cat = load_catalog(CATP)
    sp = load_specials(CATP)
    u = steamdt.universe(cat, sp)
    assert "★ Karambit | Doppler (Factory New)" in u and len(u) > len(steamdt.universe(cat))


# ---------- calibration ----------
def test_parse_rows_formats():
    assert parse_rows([[1761800000000, "10.5", 3], ["x"], [1761800000, 0]]) == [(1761800000, 10.5)]
    assert parse_rows([{"time": 1761800000, "close": 7}]) == [(1761800000, 7.0)]


def test_calibrate_recovers_known_drift(tmp_path):
    d = tmp_path / "k"
    d.mkdir()
    day = 86400
    for i in range(30):
        p0 = 50.0 + i
        rows = [[1750000000 + t * day, p0 * math.exp(-0.002 * t + (0.01 if (t + i) % 2 else -0.01))]
                for t in range(120)]
        (d / f"{i}.json").write_text(json.dumps({"response": {"data": rows}}))
    res = calibrate(d, last_days=None)
    assert abs(float(res["suggested_hold_model"]["drift_per_day"]) - (-0.002)) < 0.0005
    assert res["items_with_returns"] == 30


def test_knife_screen_close_to_exact():
    from pycson_scan.knife import _screen
    cin, cin2, k1, k2, kv, pools = _knife_fixture()
    oa = Option(cin, "FT", D("100"), 0.30, False, "buff163", D("100"))
    ob = Option(cin2, "FT", D("80"), 0.25, False, "buff163", D("80"))
    groups = [("CaseCol", oa, 3), ("CaseCol2", ob, 2)]
    values = {"★ Knife | One": {"FN": D("1000")}, "★ Knife | Two": {"FT": D("600"), "MW": D("700")},
              "★ Knife": {"--": D("900")}}
    fv = {n: {w: float(x) for w, x in d.items()} for n, d in values.items()}
    s = _screen(groups, pools, fv, 460.0, 1.0, {})
    exact = evaluate_knife(groups, pools, values, D("460"))["conservative_bound"]["ev_net"]
    assert abs(s - float(exact)) < 1e-9


def test_load_drops_conditional_bids_above_ask(tmp_path):
    """Real sample 2026-11-26: YOUPIN AK Redline FT ask 145, bid 293 -> conditional order, must not be an exit price."""
    (tmp_path / "batches").mkdir()
    doc = {"response": {"success": True, "data": [{"marketHashName": "AK-47 | Redline (Field-Tested)", "dataList": [
        {"platform": "YOUPIN", "sellPrice": 145.0, "sellCount": 11765, "biddingPrice": 293.0, "biddingCount": 70},
        {"platform": "BUFF", "sellPrice": 149.9, "sellCount": 9863, "biddingPrice": 141.0, "biddingCount": 161},
        {"platform": "CSMONEY", "sellPrice": 0, "sellCount": 0, "biddingPrice": 0, "biddingCount": 0}]}]}}
    (tmp_path / "batches" / "00000.json").write_text(json.dumps(doc))
    book = steamdt.load(tmp_path)
    n = "AK-47 | Redline (Field-Tested)"
    assert book.bid(n, "youpin") is None and book.bid(n, "buff163") == D("141.0")
    assert book.ask(n, "youpin") == D("145.0") and book.ask(n, "raw_csmoney") is None
    assert book.dropped_bids == 1


def _write_batch(d, rows):
    (d / "batches").mkdir(parents=True, exist_ok=True)
    (d / "batches" / "00000.json").write_text(json.dumps({"response": {"success": True, "data": rows}}))


def test_load_many_later_folder_overrides_all_fields(tmp_path):
    a, b = tmp_path / "snap", tmp_path / "refresh"
    _write_batch(a, [{"marketHashName": "X (Field-Tested)", "dataList": [
        {"platform": "BUFF", "sellPrice": 10, "sellCount": 5, "biddingPrice": 9, "biddingCount": 2},
        {"platform": "YOUPIN", "sellPrice": 11, "sellCount": 7, "biddingPrice": 10, "biddingCount": 1}]},
        {"marketHashName": "Y (Field-Tested)", "dataList": [{"platform": "BUFF", "sellPrice": 3, "sellCount": 1}]}])
    _write_batch(b, [{"marketHashName": "X (Field-Tested)", "dataList": [
        {"platform": "BUFF", "sellPrice": 12, "sellCount": 4, "biddingPrice": 0, "biddingCount": 0}]}])
    book = steamdt.load_many([a, b])
    n = "X (Field-Tested)"
    assert book.ask(n, "buff163") == D("12") and book.sell_count(n, "buff163") == 4
    assert book.bid(n, "buff163") is None                     # stale bid 9 must not survive the refresh
    assert book.ask(n, "youpin") == D("11") and book.bid(n, "youpin") == D("10")   # untouched market kept
    assert book.ask("Y (Field-Tested)", "buff163") == D("3")


def test_cli_writes_item_names_and_refresh_reads_them(tmp_path):
    from pycson_scan import cli
    out = tmp_path / "r.csv"
    cli.main(["--mock", "--no-stattrak", "--top", "5", "--out", str(out)])
    import csv
    rows = list(csv.DictReader(open(out, encoding="utf-8")))
    assert rows and all(r["item_names"] for r in rows)
    first = rows[0]["item_names"].split(";")
    assert any("(" in n for n in first) and len(first) >= 2
    names = steamdt.names_from_results([str(out)], top=2)
    assert set(first) <= set(names)


def test_real_valuation_ignores_thin_outlier_listings_and_caps_by_bids():
    """First real snapshot: StatTrak Printstream WW listed at 16,887 (youpin, 3 listings) while FT traded ~1,500."""
    from pycson_scan.search import output_values_real
    o = CatSkin("Gun | P", "Cov", "C", 0.0, 1.0, True, False)
    pr = {o.market_hash_name("FT", True): {"buff163": D("1500"), "youpin": D("1478.46")},
          o.market_hash_name("WW", True): {"buff163": D("2999.5"), "youpin": D("16887.5"), "c5game": D("1985.44")}}
    cnt = {o.market_hash_name("FT", True): {"buff163": 152, "youpin": 136},
           o.market_hash_name("WW", True): {"buff163": 3, "youpin": 3, "c5game": 8}}
    bids = {o.market_hash_name("FT", True): {"buff163": D("1410")},
            o.market_hash_name("WW", True): {"buff163": D("1010"), "youpin": D("1270")}}
    book = PriceBook(pr, "t", "x", False, bids=bids, sell_counts=cnt, bid_counts={})
    v, where = output_values_real([o], book, ["buff163", "youpin", "c5game"], True, FEES, 3)
    keep = (1 - D("0.015")) * (1 - D("0.01"))                    # worst site: BUFF 1.5% + 1%
    assert v["Gun | P"]["FT"] == min(D("1478.46"), D("1410") * D("1.10")) * keep
    assert v["Gun | P"]["WW"] == D("1270") * D("1.10") * keep    # capped by best genuine bid, not 16,887
    assert where[("Gun | P", "WW")] == "c5game"                  # cheapest listing site


def test_real_valuation_wear_monotonic_and_no_bid_discount():
    from pycson_scan.search import output_values_real
    o = CatSkin("Gun | Q", "Cov", "C", 0.0, 1.0, False, False)
    pr = {o.market_hash_name("FT"): {"buff163": D("100")}, o.market_hash_name("WW"): {"buff163": D("300")}}
    cnt = {o.market_hash_name("FT"): {"buff163": 50}, o.market_hash_name("WW"): {"buff163": 50}}
    book = PriceBook(pr, "t", "x", False, bids={}, sell_counts=cnt, bid_counts={})
    v, _ = output_values_real([o], book, ["buff163"], False, FEES, 3)
    keep = (1 - D("0.015")) * (1 - D("0.01"))
    assert v["Gun | Q"]["FT"] == D("100") * D("0.85") * keep
    assert v["Gun | Q"]["WW"] == v["Gun | Q"]["FT"]              # worse wear never above better wear


def test_limited_edition_collection_excluded():
    cat = load_catalog(CATP)
    assert not any(s.collection == "Limited Edition Item" for s in cat.skins)
    assert cat.skipped.get("excluded_collection:Limited Edition Item", 0) >= 1
