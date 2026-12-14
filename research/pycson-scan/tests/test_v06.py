"""v0.6: global contract optimiser (solver.py) and the nightly solve command."""
import itertools
import json
import math
import random
from decimal import Decimal as D
from pathlib import Path

from pycson_scan import engine as E
from pycson_scan.catalog import CatSkin, Catalog
from pycson_scan.prices import PriceBook
from pycson_scan.solver import GRID, Offer, best_at, build_groups, pool_breakpoints, prune
from pycson_scan.solve import read_listings, run, write_csv

ROOT = Path(__file__).resolve().parent.parent
FEES = json.loads((ROOT / "fees.json").read_text(encoding="utf-8"))


def _brute(scored, n, A):
    units = [(s, o) for s, o in scored for _ in range(min(o.qty, n))]
    W, best = math.floor(n * A * GRID + 1e-9), None
    for comb in itertools.combinations(range(len(units)), n):
        if sum(math.ceil(units[i][1].a * GRID - 1e-9) for i in comb) <= W:
            v = sum(units[i][0] for i in comb)
            best = v if best is None or v > best else best
    return best


def test_best_at_matches_brute_force_and_respects_budget_and_quantities():
    rng = random.Random(7)
    for _ in range(250):
        n = rng.choice([3, 4, 5])
        sc = [(rng.uniform(-5, 10), Offer(f"c{rng.randint(0, 2)}", f"s{i}", round(rng.random(), 3), 1.0,
                                           rng.randint(1, 3), "x")) for i in range(rng.randint(3, 7))]
        A = rng.uniform(0.05, 0.9)
        b, r = _brute(sc, n, A), best_at(sc, n, A)
        assert (b is None) == (r is None)
        if r:
            assert abs(b - r[0]) < 1e-9
            assert sum(k for _, _, k in r[1]) == n
            assert sum(math.ceil(o.a * GRID - 1e-9) * k for _, o, k in r[1]) <= math.floor(n * A * GRID + 1e-9)
            used = {}
            for _, o, k in r[1]:
                used[o.skin] = used.get(o.skin, 0) + k
            assert all(used.get(o.skin, 0) <= o.qty for _, o in sc)


def test_prune_never_drops_a_needed_offer():
    rng = random.Random(3)
    for _ in range(100):
        sc = [(rng.uniform(0, 10), Offer("c", f"s{i}", round(rng.random(), 2), 1.0, rng.randint(1, 2), "x"))
              for i in range(8)]
        A = rng.uniform(0.1, 0.8)
        full, cut = _brute(sc, 4, A), _brute(prune(sc, 4), 4, A)
        assert (full is None and cut is None) or abs(full - cut) < 1e-9


def _fixture():
    """Two collections. ColX: cheap inputs, one output whose FN is worth far more. ColY: a 'float donor' with
    very low floats but poor outputs."""
    skins = [CatSkin("In | A", "Cla", "ColX", 0.0, 1.0, False, False),
             CatSkin("Out | X", "Cov", "ColX", 0.0, 1.0, False, False),
             CatSkin("In | B", "Cla", "ColY", 0.0, 1.0, False, False),
             CatSkin("Out | Y", "Cov", "ColY", 0.0, 1.0, False, False)]
    pr, cnt = {}, {}

    def put(name, **wears):
        for w, p in wears.items():
            full = {"FN": "Factory New", "MW": "Minimal Wear", "FT": "Field-Tested", "WW": "Well-Worn",
                    "BS": "Battle-Scarred"}[w]
            pr[f"{name} ({full})"] = {"buff163": D(str(p))}
            cnt[f"{name} ({full})"] = {"buff163": 50}
    put("In | A", FN=60, MW=20, FT=10, WW=9, BS=8)
    put("Out | X", FN=900, MW=150, FT=100, WW=90, BS=80)
    put("In | B", FN=12, MW=11, FT=10, WW=9, BS=8)
    put("Out | Y", FN=110, MW=105, FT=100, WW=95, BS=90)
    bids = {k: {"buff163": v["buff163"] * D("0.97")} for k, v in pr.items()}
    return Catalog(skins, "x", {}), PriceBook(pr, "t", "x", True, bids=bids, sell_counts=cnt, bid_counts={})


def test_solver_ev_equals_validated_engine_normalized_collection_model():
    cat, book = _fixture()
    g = build_groups(cat, book, ["buff163"], ["buff163"], FEES, stattrak_modes=(False,), tiers=("Cla",))[0]
    res = g.solve(min_profit=-1e9, min_cost=0, top=500)
    assert res
    idx = cat.by_collection_tier()
    for c in res[:40]:
        inputs, nt = [], {}
        for o, k in c.items:
            s = next(x for x in cat.skins if x.name == o.skin)
            inputs += [E.Input(E.Skin(s.name, s.tier, s.collection, s.min_float, s.max_float), o.flt)] * k
            nt[s.collection] = [E.Skin(x.name, x.tier, x.collection, x.min_float, x.max_float)
                                for x in idx[(s.collection, "Cov")]]
        prices = {name: {w: D(str(v)) for w, v in d.items()} for name, d in g.vals.items()}
        r = E.evaluate(inputs, nt, prices, D(str(round(c.cost, 6))), fee_rate=D(0), eps=1e-9)
        combo = next(v for (fm, pm), v in r["combos"].items() if "NORMALIZED" in fm and "COLLECTION" in pm)
        assert abs(float(combo["ev_net"]) - c.profit) < 0.02, (c.items, combo["ev_net"], c.profit)


def test_float_donor_mix_beats_both_single_collections():
    """FN of Out|X needs average position <= 0.07. Ten FN In|A cost 600; the donor In|B FN costs 12.
    Mixing lowers nothing here by itself, so the solver must simply find the true optimum over all mixes and
    report it at least as good as any single-collection contract."""
    cat, book = _fixture()
    g = build_groups(cat, book, ["buff163"], ["buff163"], FEES, stattrak_modes=(False,), tiers=("Cla",))[0]
    best_all = g.solve(min_profit=-1e9, min_cost=0, top=1)[0]
    for col in ("ColX", "ColY"):
        single = g.solve(min_profit=-1e9, min_cost=0, top=1, collections={col})[0]
        assert best_all.profit >= single.profit - 1e-9
    assert abs(sum(p for p, *_ in best_all.outcomes) - 1.0) < 1e-9
    assert sum(k for _, k in best_all.items) == 10


def test_exact_listings_enter_as_single_units_and_are_flagged(tmp_path):
    cat, book = _fixture()
    f = tmp_path / "l.csv"
    f.write_text("skin,float,price,src\n" + "".join(f"In | A,0.0{50 + i},15,test\n" for i in range(10)), encoding="utf-8")
    ls = read_listings(f)
    assert len(ls) == 10 and ls[0]["float"] == 0.05
    res, info = run(cat, book, ["buff163"], ["buff163"], FEES, listings=ls, min_cost=0, min_input_listings=1)
    top = res[0]
    # ten FN-position listings at 15 each -> FN Out|X (900): by far the best contract, built only from listings
    assert all(o.exact and k == 1 for o, k in top.items) and len(top.items) == 10
    assert top.cost == 150 and top.profit > 600
    out = tmp_path / "s.csv"
    write_csv(out, res, {}, info)
    txt = out.read_text(encoding="utf-8-sig")
    assert "要（含指定浮漂的挂单）" in txt and "Out | X (Factory New)" in txt


def test_best_float_assumption_is_an_upper_bound_on_blind():
    cat, book = _fixture()
    kw = dict(stattrak_modes=(False,), tiers=("Cla",))
    blind = build_groups(cat, book, ["buff163"], ["buff163"], FEES, **kw)[0].solve(min_profit=-1e9, min_cost=0, top=1)[0]
    ub = build_groups(cat, book, ["buff163"], ["buff163"], FEES, float_assumption="best", **kw)[0].solve(
        min_profit=-1e9, min_cost=0, top=1)[0]
    assert ub.profit >= blind.profit - 1e-9


def test_pool_breakpoints_include_one():
    o = CatSkin("Out | O", "Cov", "C", 0.0, 0.8, False, False)
    assert 1.0 in pool_breakpoints([o]) and any(abs(b - (0.07 / 0.8 - 1e-4)) < 1e-9 for b in pool_breakpoints([o]))


# ---------- K-line: full collection, type choice, backtest ----------
def test_pick_kline_type_prefers_daily_with_longest_history():
    from pycson_scan.steamdt import kline_type_stats, pick_kline_type
    day = lambda n, step: {"data": [[1_700_000_000 + i * step, 10 + i] for i in range(n)]}
    st = {1: kline_type_stats(day(48, 3600)), 2: kline_type_stats(day(400, 86400)), 3: kline_type_stats(day(60, 7 * 86400))}
    assert abs(st[2]["spacing_days"] - 1.0) < 1e-9 and pick_kline_type(st) == 2
    assert pick_kline_type({1: kline_type_stats(day(2000, 3600)), 3: kline_type_stats(day(60, 7 * 86400))}) == 1
    assert pick_kline_type({1: {"points": 0, "spacing_days": None, "span_days": 0}}) is None


def test_kline_gz_collection_resumes_and_calibrate_reads_it(tmp_path):
    from pycson_scan import steamdt
    from pycson_scan.calibrate import iter_kline_files, load_kline_file

    class R:
        def __init__(self, b): self.b = b
        def read(self): return self.b
        def __enter__(self): return self
        def __exit__(self, *a): return False
    calls = []

    def opener(req, timeout):
        calls.append(json.loads(req.data)["marketHashName"])
        return R(json.dumps({"success": True, "data": [[1761800000, 10.0], [1761886400, 10.5]]}).encode())
    names = ["A (Field-Tested)", "B (Field-Tested)"]
    steamdt.collect_kline(tmp_path, "k", names, 2, opener=opener, sleep=lambda s: None, max_items=1, gz=True)
    st = steamdt.collect_kline(tmp_path, "k", names, 2, opener=opener, sleep=lambda s: None, gz=True)
    assert st["done"] == 2 and len(calls) == 2
    files = iter_kline_files(tmp_path / "kline" / "t2_BUFF")
    assert len(files) == 2 and load_kline_file(files[0])["response"]["data"][0][1] == 10.0


def _bt_fixture(tmp_path, souvenir_price=None):
    import gzip
    cat = Catalog([CatSkin("In | A", "Cla", "ColX", 0.0, 1.0, False, souvenir_price is not None),
                   CatSkin("Out | X", "Cov", "ColX", 0.0, 1.0, False, False)], "x", {})
    kd = tmp_path / "k"
    kd.mkdir()
    d0 = 20000
    wn = {"FN": "Factory New", "MW": "Minimal Wear", "FT": "Field-Tested", "WW": "Well-Worn", "BS": "Battle-Scarred"}
    series = [("In | A", lambda d: 10.0), ("Out | X", lambda d: 140.0 if 5 <= d - d0 <= 9 else 95.0)]
    if souvenir_price is not None:
        series.append(("Souvenir In | A", lambda d: souvenir_price))
    i = 0
    for base, price_of in series:
        for w in wn:
            # real row shape: [time, open, close, high, low]; open = previous close
            bump = {"FN": 20.0, "MW": 10.0, "FT": 0.0, "WW": 2.0, "BS": 4.0}[w] if base.endswith("In | A") else 0.0
            rows = [[str((d0 + k) * 86400 + 3600), price_of(d0 + k - 1) + bump, price_of(d0 + k) + bump, 999.0, 1.0]
                    for k in range(30)]
            (kd / f"{i}.json.gz").write_bytes(gzip.compress(json.dumps(
                {"name": f"{base} ({wn[w]})", "response": {"data": rows}}).encode()))
            i += 1
    return cat, kd, d0


def test_backtest_uses_close_smooths_spikes_and_models_depth(tmp_path):
    from pycson_scan import backtest as B
    cat, kd, d0 = _bt_fixture(tmp_path)
    assert B.load_history(kd)["Out | X (Field-Tested)"][d0 + 5] == 140.0        # close, not open (95)
    out = tmp_path / "bt"
    r = B.run(kd, out, days=29, step=1, forward=3, min_cost=0, top=5, catalog=cat, fees=FEES, workers=2)
    assert r["done"] == r["total"] and (out / "BT_DONE.txt").exists()
    s = B.report(out, min_profit=20, min_roi=0.05)
    fl, la = s["scenarios"]["floor"], s["scenarios"]["ladder3"]
    # output spikes on days 5..9; valued at min(close, median of 5 closes) -> counts only from the 3rd spike day
    assert fl["days_with_a_qualifying_family"] == 3 and fl["episodes"] == 1 and fl["episodes_3_days_or_more"] == 1
    assert la["days_with_a_qualifying_family"] == 3
    floor_day = json.loads((out / "floor" / f"{d0 + 8}.json").read_text(encoding="utf-8"))["contracts"][0]
    ladder_day = json.loads((out / "ladder3" / f"{d0 + 8}.json").read_text(encoding="utf-8"))["contracts"][0]
    assert floor_day["cost"] == 100.0 and floor_day["est_units"] == 0
    assert ladder_day["cost"] == round(3 * 10 + 7 * 11.5, 2) and ladder_day["est_units"] == 7
    assert ladder_day["items"] == [["In | A", "FT", 10]]        # quoted + estimated units merged into one line
    # bought on days 7..9, sold 3 days later after the spike ended -> realised loss every time
    assert fl["realised_share_positive"] == 0.0
    assert (out / "bt2_families.csv").exists() and (out / "bt2_months.csv").exists()


def test_backtest_excludes_souvenir_inputs_before_the_rule_change(tmp_path):
    from pycson_scan import backtest as B
    cat, kd, d0 = _bt_fixture(tmp_path, souvenir_price=2.0)       # souvenir inputs far cheaper than normal ones
    for name, since in (("before", B.date_of(d0 + 100)), ("after", B.date_of(d0))):
        out = tmp_path / name
        B.run(kd, out, days=29, step=1, forward=0, min_cost=0, top=5, catalog=cat, fees=FEES, workers=1,
              scenarios=("floor",), souvenir_from=since)
        day = json.loads((out / "floor" / f"{d0 + 20}.json").read_text(encoding="utf-8"))
        assert any(c["souv"] for c in day["contracts"]) == (name == "after")


def test_kline_all_marks_items_without_data_instead_of_retrying_forever(tmp_path):
    from pycson_scan import steamdt

    class R:
        def __init__(self, b): self.b = b
        def read(self): return self.b
        def __enter__(self): return self
        def __exit__(self, *a): return False
    calls = []

    def opener(req, timeout):
        n = json.loads(req.data)["marketHashName"]
        calls.append(n)
        if n.startswith("Missing"):
            return R(json.dumps({"success": False, "errorCode": 1001, "errorMsg": "no data"}).encode())
        return R(json.dumps({"success": True, "data": [[1761800000, 10.0]]}).encode())
    st = steamdt.collect_kline(tmp_path, "k", ["Missing (Field-Tested)", "A (Field-Tested)"], 2, opener=opener,
                               sleep=lambda s: None, gz=True)
    assert st["done"] == 2 and calls.count("Missing (Field-Tested)") == 2
    st = steamdt.collect_kline(tmp_path, "k", ["Missing (Field-Tested)", "A (Field-Tested)"], 2, opener=opener,
                               sleep=lambda s: None, gz=True)
    assert len(calls) == 3      # nothing asked again


def test_depth_ladder_limits_units_at_the_quoted_price():
    """33 listings, cheapest 54.8 (real case 2026-11-28: only 3 near the floor). Ladder: 3 units at the quote,
    the rest at an estimated +15%; 'floor' keeps the old optimistic 10 units."""
    cat = Catalog([CatSkin("In | A", "Cla", "ColX", 0.0, 1.0, False, False),
                   CatSkin("Out | X", "Cov", "ColX", 0.0, 0.5, False, False)], "x", {})
    pr = {"In | A (Field-Tested)": {"buff163": D("54.8")}, "Out | X (Field-Tested)": {"buff163": D("600")}}
    cnt = {"In | A (Field-Tested)": {"buff163": 33}, "Out | X (Field-Tested)": {"buff163": 40}}
    book = PriceBook(pr, "t", "x", True, bids={"Out | X (Field-Tested)": {"buff163": D("590")}}, sell_counts=cnt,
                     bid_counts={})
    kw = dict(stattrak_modes=(False,), tiers=("Cla",))
    lad = build_groups(cat, book, ["buff163"], ["buff163"], FEES, **kw)[0]
    offers = sorted(lad.offers, key=lambda o: o.price)
    assert [(o.qty, o.est) for o in offers] == [(3, False), (10, True)]
    assert abs(offers[1].price - 54.8 * 1.15) < 1e-9 and offers[1].floor == 54.8
    c = lad.solve(min_profit=-1e9, min_cost=0, top=1)[0]
    assert abs(c.cost - (3 * 54.8 + 7 * 54.8 * 1.15)) < 1e-6
    flo = build_groups(cat, book, ["buff163"], ["buff163"], FEES, depth="floor", **kw)[0]
    assert abs(flo.solve(min_profit=-1e9, min_cost=0, top=1)[0].cost - 548) < 1e-6
    res, info = run(cat, book, ["buff163"], ["buff163"], FEES, min_cost=0, min_profit=-1e9)
    import io, tempfile, os
    f = os.path.join(tempfile.mkdtemp(), "o.csv")
    write_csv(f, res, {}, info)
    txt = open(f, encoding="utf-8-sig").read()
    assert "待核对：7 件是估计价" in txt and "最便宜的 10 件" in txt
