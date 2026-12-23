"""v0.7: listing-level collectors, real listings replacing estimated depth, parallel solve, user filters,
machine-readable output, paper-trade ledger, watcher."""
import io
import json
import urllib.error
from decimal import Decimal as D
from pathlib import Path

from pycson_scan import ledger, listings, steamdt, targets, watch
from pycson_scan.catalog import CatSkin, Catalog
from pycson_scan.prices import PriceBook
from pycson_scan.solve import family_of, load_filters, run, to_records, write_buylist
from pycson_scan.solver import build_groups

ROOT = Path(__file__).resolve().parent.parent
FEES = json.loads((ROOT / "fees.json").read_text(encoding="utf-8"))
FULL = {"FN": "Factory New", "MW": "Minimal Wear", "FT": "Field-Tested", "WW": "Well-Worn", "BS": "Battle-Scarred"}


class Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False


def _fixture(in_a_ft=10, cnt_in=50):
    skins = [CatSkin("In | A", "Cla", "ColX", 0.0, 1.0, True, False),
             CatSkin("Out | X", "Cov", "ColX", 0.0, 1.0, True, False),
             CatSkin("In | B", "Cla", "ColY", 0.0, 1.0, False, False),
             CatSkin("Out | Y", "Cov", "ColY", 0.0, 1.0, False, False)]
    pr, cnt = {}, {}

    def put(name, n, **wears):
        for w, p in wears.items():
            pr[f"{name} ({FULL[w]})"] = {"buff163": D(str(p)), "c5game": D(str(p))}
            cnt[f"{name} ({FULL[w]})"] = {"buff163": n, "c5game": n}
    put("In | A", cnt_in, FN=60, MW=20, FT=in_a_ft, WW=9, BS=8)
    put("StatTrak™ In | A", cnt_in, FN=90, MW=30, FT=15, WW=13, BS=12)
    put("Out | X", 50, FN=900, MW=150, FT=100, WW=90, BS=80)
    put("StatTrak™ Out | X", 50, FN=1500, MW=250, FT=200, WW=150, BS=130)
    put("In | B", cnt_in, FN=12, MW=11, FT=10, WW=9, BS=8)
    put("Out | Y", 50, FN=110, MW=105, FT=100, WW=95, BS=90)
    bids = {k: {m: v * D("0.97") for m, v in d.items()} for k, d in pr.items()}
    return Catalog(skins, "x", {}), PriceBook(pr, "t", "x", True, bids=bids, sell_counts=cnt, bid_counts={})


# ------------------------------------------------------------------------------------------- listings
def test_parse_name():
    assert listings.parse_name("StatTrak™ AUG | Fleet Flock (Field-Tested)") == {
        "skin": "AUG | Fleet Flock", "wear": "FT", "stattrak": True, "souvenir": False}
    assert listings.parse_name("Souvenir MAG-7 | Prism Terrace (Factory New)")["souvenir"] is True
    assert listings.parse_name("Sticker | Something") is None


def _c5_opener(book, calls, fail=None):
    """book: name -> list of (id, float, cny). Serves the stat call and paged product calls."""
    ids = {n: str(1000 + i) for i, n in enumerate(book)}
    by_id = {v: k for k, v in ids.items()}

    def opener(req, timeout=40):
        url = req.full_url
        assert "app-key=K" in url
        body = json.loads(req.data.decode())
        calls.append(url.split("?")[0].rsplit("/", 1)[-1])
        if fail == "auth" and "/products/" in url:
            raise urllib.error.HTTPError(url, 401, "no", {}, None)
        if url.split("?")[0].endswith("/stat/hash/name"):
            assert body["appId"] == 730
            return Resp(json.dumps({"success": True, "data": {
                n: {"itemId": int(ids[n]), "sellPrice": min(r[2] for r in book[n]), "sellCount": len(book[n])}
                for n in body["marketHashNames"] if n in book and book[n]}}).encode())
        rows = book[by_id[url.split("?")[0].rsplit("/", 1)[-1]]]
        ps, pn = body["pageSize"], body["pageNum"]
        page = rows[(pn - 1) * ps: pn * ps]
        return Resp(json.dumps({"success": True, "data": {"total": len(rows), "pages": -(-len(rows) // ps), "list": [
            {"id": i, "cnyPrice": p, "price": p / 7, "marketHashName": by_id[url.split("?")[0].rsplit("/", 1)[-1]],
             "assetInfo": {"wear": str(f), "paintSeed": 1}} for i, f, p in page]}}).encode())
    return opener


def test_c5_collect_pages_resumes_and_loads_in_solver_format(tmp_path):
    a, b = "In | A (Field-Tested)", "StatTrak™ In | A (Minimal Wear)"
    book = {a: [(f"a{i}", 0.16 + i * 0.001, 10 + i * 0.1) for i in range(70)], b: [("b1", 0.08, 30.0)]}
    calls = []
    st = listings.collect(tmp_path, "K", [a, b, "Not a skin", "In | B (Field-Tested)"], limit=60,
                          opener=_c5_opener(book, calls), sleep=lambda s: None)
    assert st == {"done": 3, "total": 3, "errors": 0} and (tmp_path / "LISTINGS_DONE.txt").exists()
    assert calls.count("name") == 1 and len(calls) == 1 + 2 + 1          # one stat call, 2 pages for a, 1 for b
    calls2 = []
    assert listings.collect(tmp_path, "K", [a, b], opener=_c5_opener(book, calls2), sleep=lambda s: None)["done"] == 2
    assert calls2 == []                                                  # everything on disk already
    ls = listings.load(tmp_path)
    assert len(ls) == 61 and {x["skin"] for x in ls} == {"In | A"}
    st_rows = [x for x in ls if x["stattrak"]]
    assert st_rows == [{"skin": "In | A", "float": 0.08, "price": 30.0, "stattrak": True, "souvenir": False,
                        "src": "c5#b1", "fetched_at": st_rows[0]["fetched_at"], "covers": "c5game"}]
    assert all(x["covers"] == "c5game" for x in ls)                      # cheapest listing is in the fetched page
    assert listings.load(tmp_path, max_age_s=10, now=lambda: 4e9) == []  # too old -> ignored
    out = tmp_path / "x.csv"
    assert listings.export_csv(tmp_path, out) == 61 and "c5#a0" in out.read_text(encoding="utf-8-sig")


def test_c5_listing_without_the_floor_does_not_replace_the_band_quote(tmp_path):
    a = "In | A (Field-Tested)"
    rows = [(f"a{i}", 0.2, 30 - i * 0.1) for i in range(120)]            # served most expensive first
    listings.collect(tmp_path, "K", [a], limit=50, opener=_c5_opener({a: rows}, []), sleep=lambda s: None)
    ls = listings.load(tmp_path)
    assert len(ls) == 50 and all(x["covers"] is None for x in ls)


def test_collect_stops_on_auth_error(tmp_path):
    a = "In | A (Field-Tested)"
    st = listings.collect(tmp_path, "K", [a], opener=_c5_opener({a: [("a", 0.2, 1.0)]}, [], fail="auth"),
                          sleep=lambda s: None)
    assert st["done"] == 0 and (tmp_path / "STOPPED_auth.txt").exists()


def test_csfloat_both_reply_shapes_and_usd_conversion():
    rows = [{"id": "1", "price": 1234, "state": "listed", "item": {"float_value": 0.0712, "market_hash_name": "X"}},
            {"id": "2", "price": 999, "state": "sold", "item": {"float_value": 0.07}},
            {"id": "3", "price": "bad", "item": {"float_value": 0.07}}]
    for shape in (rows, {"data": rows}):
        def opener(req, timeout=40, shape=shape):
            assert req.headers["Authorization"] == "K" and "sort_by=lowest_price" in req.full_url
            assert "max_float=0.080000" in req.full_url
            return Resp(json.dumps(shape).encode())
        out, _ = listings.csfloat_listings("K", "X", max_float=0.08, usd_cny=7.0, opener=opener)
        assert out == [{"id": "1", "float": 0.0712, "price": 86.38, "name": "X", "usd": 12.34}]


# ------------------------------------------------------------------- listings replace the estimated depth
def test_covering_listings_replace_the_band_quote_of_that_market_only():
    cat, book = _fixture()
    kw = dict(stattrak_modes=(False,), tiers=("Cla",))
    plain = build_groups(cat, book, ["buff163", "c5game"], ["buff163"], FEES, **kw)[0]
    n_ft = sum(o.skin == "In | A" and o.label.startswith("FT") for o in plain.offers)
    ls = [{"skin": "In | A", "stattrak": False, "souvenir": False, "float": 0.2 + i / 100, "price": 10.0,
           "src": f"c5#{i}", "covers": "c5game"} for i in range(3)]
    g = build_groups(cat, book, ["buff163", "c5game"], ["buff163"], FEES, listings=ls, **kw)[0]
    ft = [o for o in g.offers if o.skin == "In | A" and (o.label.startswith("FT") or o.exact)]
    assert sum(o.exact for o in ft) == 3
    assert not any("c5game" in o.label and not o.exact for o in ft)       # C5 band quote gone
    assert any("buff163" in o.label for o in ft)                          # BUFF band quote kept
    assert n_ft == 2 and sum(not o.exact and not o.est for o in ft) == 1
    star = [dict(x, covers="*") for x in ls]
    g2 = build_groups(cat, book, ["buff163", "c5game"], ["buff163"], FEES, listings=star, **kw)[0]
    assert all(o.exact for o in g2.offers if o.skin == "In | A" and 0.15 <= o.flt < 0.38)
    assert any(o.skin == "In | A" and o.label.startswith("MW") for o in g2.offers)   # other bands untouched


# ------------------------------------------------------------------------- solve: workers, filters, outputs
def test_parallel_solve_gives_the_same_answer():
    cat, book = _fixture()
    a, _ = run(cat, book, ["buff163"], ["buff163"], FEES, min_cost=0, min_profit=-1e9, workers=1)
    b, info = run(cat, book, ["buff163"], ["buff163"], FEES, min_cost=0, min_profit=-1e9, workers=2)
    assert info["workers"] == 2 and len(a) == len(b) > 0
    assert [(c.key(), round(c.profit, 6)) for c in a] == [(c.key(), round(c.profit, 6)) for c in b]


def test_user_filters_restrict_the_search(tmp_path):
    cat, book = _fixture()
    base = dict(min_cost=0, min_profit=-1e9)
    allr, _ = run(cat, book, ["buff163"], ["buff163"], FEES, **base)
    assert any(c.stattrak for c in allr) and any(not c.stattrak for c in allr)
    no_st, _ = run(cat, book, ["buff163"], ["buff163"], FEES, filters={**base, "allow_stattrak": False})
    assert no_st and not any(c.stattrak for c in no_st)
    cheap, _ = run(cat, book, ["buff163"], ["buff163"], FEES, filters={**base, "max_cost": 95})
    assert cheap and all(c.cost <= 95 for c in cheap)
    one, _ = run(cat, book, ["buff163"], ["buff163"], FEES, filters={**base, "max_collections": 1})
    assert one and all(len({o.cid for o, _ in c.items}) == 1 for c in one)
    only_y, _ = run(cat, book, ["buff163"], ["buff163"], FEES, filters={**base, "include_collections": ["ColY"]})
    assert only_y and all({o.cid for o, _ in c.items} == {"ColY"} for c in only_y)
    safe, _ = run(cat, book, ["buff163"], ["buff163"], FEES, filters={**base, "min_p_win": 1.0})
    assert all(c.p_profit >= 1.0 for c in safe)
    f = tmp_path / "f.json"
    f.write_text(json.dumps({"_comment": "x", "min_cost": 100, "max_cost": 1000}))
    assert load_filters(f) == {"min_cost": 100, "max_cost": 1000}     # only what the file says
    wide, _ = run(cat, book, ["buff163"], ["buff163"], FEES, min_profit=-1e9, filters={"min_cost": 0, "max_cost": None})
    assert wide and any(c.stattrak for c in wide)                       # null = no limit; other settings untouched
    f.write_text(json.dumps({"tiers": ["Classified"]}))
    try:
        load_filters(f)
        assert False
    except SystemExit as e:
        assert "Classified" in str(e)
    f.write_text(json.dumps({"max_cots": 1}))
    try:
        load_filters(f)
        assert False, "a misspelled filter must not be ignored silently"
    except SystemExit as e:
        assert "max_cots" in str(e)


def test_records_and_buy_list(tmp_path):
    cat, book = _fixture()
    ls = [{"skin": "In | A", "stattrak": False, "souvenir": False, "float": 0.05 + i / 1000, "price": 15.0,
           "src": f"c5#{i}"} for i in range(10)]
    res, _ = run(cat, book, ["buff163"], ["buff163"], FEES, listings=ls, min_cost=0, min_input_listings=1)
    recs = to_records(res, "snapX")
    top = recs[0]
    assert top["exact"] and top["snapshot"] == "snapX" and len(top["items"]) == 10 and top["cost"] == 150
    assert abs(sum(o["p"] for o in top["outcomes"]) - 1) < 1e-6 and family_of(top) == "In | A"
    json.dumps(recs)                                                     # serialisable
    blind = next(r for r in recs if not r["exact"] and all(i["band"] for i in r["items"]))
    assert {i["band"] for i in blind["items"]} <= set(FULL)
    f = tmp_path / "buy.csv"
    write_buylist(f, res, {"In | A": "材料A"})
    lines = f.read_text(encoding="utf-8-sig").splitlines()
    assert lines[1].startswith("1,") and "材料A" in lines[1] and "指定这一件" in lines[1] and "c5#" in lines[1]
    assert sum(ln.startswith("1,") for ln in lines) == 10               # one line per unit to buy


# ----------------------------------------------------------------------------------------------- ledger
def _doc(cat, book, when, **kw):
    res, _ = run(cat, book, ["buff163"], ["buff163"], FEES, min_cost=0, **kw)
    return {"data_time": when, "contracts": to_records(res, f"snap@{when}")}


def test_ledger_records_once_marks_against_later_prices_and_reports(tmp_path):
    cat, book = _fixture(in_a_ft=5)          # FT In|A at 5 -> ten of them (50) give FT Out|X (~100): a signal
    doc = _doc(cat, book, 1_000_000)
    assert doc["contracts"]
    r1 = ledger.record(tmp_path, doc)
    fams = {ledger.family(c) for c in doc["contracts"] if c["profit"] > 0}
    assert r1["new"] == len(fams) > 0                                   # one line per family, not per variant
    assert ledger.record(tmp_path, doc) == {"new": 0, "known": len(fams)}
    later_same = dict(doc, data_time=1_000_000 + 3600)                  # a watcher solving again an hour later
    assert ledger.record(tmp_path, later_same)["new"] == 0
    sig = next(s for s in ledger._read(tmp_path / "signals.jsonl") if s["family"] == "In | A")
    # later: the output lost 30% and the input doubled
    cat2, book2 = _fixture(in_a_ft=10)
    for w in FULL.values():
        for m in ("buff163", "c5game"):
            book2.prices[f"Out | X ({w})"][m] *= D("0.7")
            book2.bids[f"Out | X ({w})"][m] *= D("0.7")
    pr = ledger.Pricer(cat2, book2, ["buff163"], ["buff163"], FEES)
    assert ledger.mark(tmp_path, pr, 1_000_000, "same-time")["marked"] == 0          # not later -> nothing
    m = ledger.mark(tmp_path, pr, 1_000_000 + 8 * 86400, "snapL")
    assert m["marked"] == len(fams)
    assert ledger.mark(tmp_path, pr, 1_000_000 + 8 * 86400, "snapL")["marked"] == 0  # idempotent per snapshot
    mk = next(x for x in ledger._read(tmp_path / "marks.jsonl") if x["id"] == sig["id"])
    assert mk["age_days"] == 8.0 and mk["held"] < sig["profit"] and mk["value_now"] < sig["value"]
    assert abs(mk["held"] - (mk["value_now"] - sig["cost"])) < 0.011
    assert mk["cost_now"] > sig["cost"] and abs(mk["reentry"] - (mk["value_now"] - mk["cost_now"])) < 0.011
    assert mk["reentry"] < mk["held"]
    rep = ledger.report(tmp_path, {"In | A": "材料A"}, tmp_path / "fam.csv")
    assert rep["signals"] == rep["marked"] == len(fams) and "7-14天" in rep["by_age"]
    assert rep["all"]["held_mean"] < rep["all"]["predicted_mean"]
    assert "材料A" in (tmp_path / "fam.csv").read_text(encoding="utf-8-sig")


# ------------------------------------------------------------------------------------------------ watch
def test_grade_and_diff():
    r = {"profit": 30, "score": 1.2}
    assert watch.grade(r) == "强" and watch.grade({"profit": 30, "score": 0.2}) == "中"
    assert watch.grade({"profit": 3, "score": 0.2}) == "弱" and watch.grade({"profit": -1, "score": 0}) == "无"
    a = {"f1": {"grade": "弱", "profit": 3, "score": .2}, "f2": {"grade": "中", "profit": 30, "score": .6}}
    b = {"f1": {"grade": "强", "profit": 40, "score": 1.5}, "f3": {"grade": "弱", "profit": 2, "score": .1}}
    assert [(k, f) for k, f, _ in watch.diff(a, b)] == [("变强", "f1"), ("消失", "f2"), ("新", "f3")]
    assert watch.diff(b, b) == []


def test_watcher_refreshes_hot_names_and_reports_a_new_signal_at_once(tmp_path):
    cat, book = _fixture()                                  # FT In|A costs 10: ten of them = 100 -> no profit
    names = sorted(book.prices)
    base = tmp_path / "snapB"
    (base / "batches").mkdir(parents=True)
    state = {"ft": 10.0}

    def reply(ns):
        data = []
        for n in ns:
            p = float(book.prices[n]["buff163"])
            if n == "In | A (Field-Tested)":
                p = state["ft"]
            data.append({"marketHashName": n, "dataList": [
                {"platform": "BUFF", "sellPrice": p, "sellCount": 50, "biddingPrice": round(p * 0.97, 2),
                 "biddingCount": 5}]})
        return {"success": True, "data": data, "errorCode": 0}
    (base / "batches" / "00000.json").write_text(json.dumps({"fetched_at": 1, "names": names, "response": reply(names)}))
    calls, said = [], []

    def opener(req, timeout=60):
        ns = json.loads(req.data.decode())["marketHashNames"]
        calls.append(ns)
        return Resp(json.dumps(reply(ns)).encode())
    kw = dict(hot_n=100, sweep_per_round=1, interval=0, workers=1, opener=opener, sleep=lambda s: None,
              zh={"In | A": "材料A"}, ledger=tmp_path / "led", say=said.append, names=names,
              filters={"min_cost": 0, "allow_stattrak": False})
    out = tmp_path / "w"
    r1 = watch.watch(out, "K", [str(base)], cat, FEES, ["buff163"], ["buff163"], max_rounds=1, **kw)
    assert r1["round"] == 1 and len(calls) == 1                       # round 1: no hot list yet, one sweep call
    assert not any("材料A" in s and "新" in s for s in said)
    hot_before = len(calls)
    state["ft"] = 4.0                                                 # the price drops: 10 x 4 = 40 -> FT Out|X ~100
    r2 = watch.watch(out, "K", [str(base)], cat, FEES, ["buff163"], ["buff163"], max_rounds=2, **kw)
    assert r2["round"] == 2
    # the restarted watcher has no hot list in memory: it first solves, then round 3 would refresh. Run one more.
    r3 = watch.watch(out, "K", [str(base)], cat, FEES, ["buff163"], ["buff163"], max_rounds=3, **kw)
    assert r3["round"] == 3 and len(calls) > hot_before
    assert any("In | A (Field-Tested)" in c for c in calls)
    assert any("材料A" in s for s in said), said
    live = (out / "LIVE.txt").read_text(encoding="utf-8")
    assert "PYCSON 实时看板" in live and "材料A" in live
    page = (out / "LIVE.html").read_text(encoding="utf-8")
    assert 'http-equiv="refresh"' in page and "材料A" in page and "最近的变化" in page
    assert ledger._read(tmp_path / "led" / "signals.jsonl")           # written down automatically
    hits = json.loads((out / "hits.json").read_text(encoding="utf-8"))
    assert hits.get("In | A (Field-Tested)", 0) >= 1                  # the name earned weight
    (out / "STOP").write_text("")
    n = len(calls)
    watch.watch(out, "K", [str(base)], cat, FEES, ["buff163"], ["buff163"], max_rounds=9, **kw)
    assert len(calls) == n and any("STOP" in s for s in said)


def test_watcher_stops_on_rejected_key(tmp_path):
    cat, book = _fixture()

    def opener(req, timeout=60):
        raise urllib.error.HTTPError(req.full_url, 401, "no", {}, None)
    r = watch.watch(tmp_path, "K", [], cat, FEES, ["buff163"], ["buff163"], interval=0, opener=opener,
                    sleep=lambda s: None, names=sorted(book.prices), max_rounds=2, say=lambda s: None)
    assert r["stopped"] == "auth" and (tmp_path / "STOPPED_auth.txt").exists()


# ---------------------------------------------------------------------------------------------- targets
def test_targets_name_the_bands_worth_fetching_with_a_float_cap_and_a_break_even_price():
    cat, book = _fixture()
    rows = targets.build(cat, book, ["buff163"], ["buff163"], FEES, n_names=20, min_cost=0)
    assert rows and all(listings.parse_name(r["market_hash_name"]) for r in rows)
    r = next(r for r in rows if r["why"] == "浮漂上限")
    assert 0 <= r["float_cap"] <= 1 and r["breakeven_price"] > 0 and r["floor"] > 0
    assert len({x["market_hash_name"] for x in rows}) == len(rows)


# ------------------------------------------------------------------ solver speed-ups must not change answers
def test_pruned_solver_equals_plain_dp_on_many_listing_like_offers():
    """Reduced-cost fixing, the core step and the bound inside the DP are exact: same optimum as the plain DP."""
    import random
    from pycson_scan.solver import Offer, _dp, best_at, prune
    rng = random.Random(11)
    for trial in range(60):
        m = rng.choice([30, 120, 400])
        scored = []
        for i in range(m):
            a = rng.random() ** rng.choice([1, 2])
            price = rng.uniform(5, 60) * (1 + 0.4 * (1 - a))             # better floats cost more
            scored.append((rng.uniform(20, 70) - price, Offer("c", f"s{i}", a, price, rng.choice([1, 1, 1, 3, 10]), "x")))
        A = rng.choice([0.03, 0.07, 0.15, 0.3, 0.6])
        thr = rng.choice([-1e300, -1e9, 0.0, 50.0])
        got = best_at(scored, 10, A, thr)
        sc = prune(scored, 10)
        ref = _dp([t for t in sc if t[1].a * 2000 <= 10 * A * 2000 + 1], 10, 10 * A + 1e-12)
        if ref is None or ref[0] < thr:
            assert got is None or got[0] < thr + 1e-6
            continue
        assert got is not None and abs(got[0] - ref[0]) < 1e-6, (trial, got and got[0], ref[0])
        assert sum(k for _s, _o, k in got[1]) == 10
        assert sum(o.a * k for _s, o, k in got[1]) <= 10 * A + 1e-9


# ---------------------------------------------------------------------------------------------- predict
def test_predict_gives_exact_output_floats_and_chances():
    from pycson_scan.predict import predict, resolve
    cat, _ = _fixture()
    a, b = resolve("In | A", cat, {}), resolve("材料B", cat, {"In | B": "材料B"})
    res = predict([(a, 0.10)] * 6 + [(b, 0.30)] * 4, cat)
    assert abs(res["A"] - 0.18) < 1e-12
    outs = {o["skin"]: o for o in res["outcomes"]}
    assert abs(outs["Out | X"]["p"] - 0.6) < 1e-12 and abs(outs["Out | Y"]["p"] - 0.4) < 1e-12
    assert abs(outs["Out | X"]["float"] - 0.18) < 1e-12 and outs["Out | X"]["wear"] == "FT"
    for bad in ([(a, 0.1)] * 9, [(a, 1.5)] * 10, [(a, 0.1)] * 9 + [(resolve("Out | X", cat, {}), 0.1)]):
        try:
            predict(bad, cat)
            assert False
        except ValueError:
            pass
    try:
        predict([(b, 0.1)] * 10, cat, stattrak=True)        # In | B has no StatTrak version
        assert False
    except ValueError:
        pass


# ---------------------------------------------------------------------------------------------- fodder
def test_fodder_table_finds_cheap_qualifying_listings_and_the_gap():
    from pycson_scan import fodder
    cat, book = _fixture()
    skins = [CatSkin("In | A", "Cla", "ColX", 0.0, 0.5, True, False)] + list(cat.skins[1:])
    cat = Catalog(skins, "x", {})                  # In|A spans 0-0.5: thresholds fall INSIDE its wear bands
    mk = lambda f, p, i: {"skin": "In | A", "stattrak": False, "souvenir": False, "float": f, "price": p, "src": f"c5#{i}"}
    ls = [mk(0.010, 30, 1), mk(0.020, 12, 2), mk(0.030, 40, 3), mk(0.034, 45, 4),      # qualify (cap 0.03495)
          mk(0.040, 9, 5), mk(0.050, 9.5, 6), mk(0.060, 10, 7)]                        # FN but above the threshold
    rows = fodder.table(cat, book, ["buff163"], ["buff163"], FEES, ls)
    r = next(x for x in rows if x["band"] == "FN")
    assert abs(r["cap"] - 0.0349) < 1e-3 and r["n_band"] == 7 and r["n_q"] == 4 and r["floor"] == 9
    assert r["q1"] == 12 and r["q1_float"] == 0.02 and r["q1_src"] == "c5#2" and r["q3"] == 40
    assert r["slot"] > 45 and r["below_n"] == 4 and abs(r["below_gain"] - (4 * r["slot"] - 127)) < 0.05
    assert r["ten"] is None and r["q10"] is None                    # fewer than ten qualifying listings
    assert abs(r["gap"] - (40 * (1 - 0.015) - 12)) < 0.011
    assert r["above_n"] == 2 and r["above_min"] == 9               # (cap, cap + half the qualifying width]
    assert abs(r["ratio"] - 12 / r["slot"]) < 1e-3
    s = fodder.summary(rows)
    assert s["with_qualifying_listings"] >= 1 and s["cheapest_qualifying_below_value"] >= 1
    assert s["cheapest_30pct_below_third"] >= 1
    ten = [mk(0.001 * i, 20.0, 100 + i) for i in range(1, 11)]
    r2 = next(x for x in fodder.table(cat, book, ["buff163"], ["buff163"], FEES, ten) if x["band"] == "FN")
    assert r2["n_q"] == 10 and abs(r2["ten"] - (10 * r2["slot"] - 200)) < 0.05 and r2["q10"] == 20


def test_collect_stops_after_ten_failures_in_a_row(tmp_path):
    names = [f"In | A ({w})" for w in FULL.values()] * 1 + [f"StatTrak™ In | A ({w})" for w in FULL.values()] + \
            [f"In | B ({w})" for w in FULL.values()]
    calls = []

    def opener(req, timeout=40):
        calls.append(1)
        if req.full_url.split("?")[0].endswith("/stat/hash/name"):
            body = json.loads(req.data.decode())
            return Resp(json.dumps({"success": True, "data": {n: {"itemId": 7, "sellPrice": 1, "sellCount": 1}
                                                              for n in body["marketHashNames"]}}).encode())
        raise urllib.error.HTTPError(req.full_url, 429, "slow down", {}, None)
    st = listings.collect(tmp_path, "K", names, opener=opener, sleep=lambda s: None)
    assert st["done"] == 0 and st["errors"] == 10 and (tmp_path / "STOPPED_errors.txt").exists()
    assert len(calls) == 1 + 10                                     # did not hammer all 15 items


def test_c5_price_lookup_falls_back_to_the_other_documented_path_and_field_names():
    seen = []

    def opener(req, timeout=40):
        path = req.full_url.split("?")[0]
        seen.append(path.rsplit("/", 1)[-1])
        if path.endswith("/stat/hash/name"):
            raise urllib.error.HTTPError(req.full_url, 404, "gone", {}, None)
        assert path.endswith("/merchant/product/price/batch")
        return Resp(json.dumps({"success": True, "errorCode": 0, "data": {
            "In | A (Field-Tested)": {"itemId": "1098", "marketHashName": "In | A (Field-Tested)", "price": 391.0,
                                      "count": 104, "website": "x"}}}).encode())
    ids = listings.c5_item_ids("K", ["In | A (Field-Tested)"], opener=opener)
    assert ids == {"In | A (Field-Tested)": {"itemId": "1098", "sellPrice": 391.0, "sellCount": 104}}
    assert seen == ["name", "batch"]

    def denied(req, timeout=40):
        raise urllib.error.HTTPError(req.full_url, 401, "no", {}, None)
    try:
        listings.c5_item_ids("K", ["x"], opener=denied)
        assert False
    except urllib.error.HTTPError as e:
        assert e.code == 401                                            # a rejected key is not retried elsewhere


def test_watcher_drops_stale_batches_and_survives_failing_rounds(tmp_path, monkeypatch):
    import os
    cat, book = _fixture()
    names = sorted(book.prices)
    old = tmp_path / "sweep" / "batches"
    old.mkdir(parents=True)
    (old / "00000.json").write_text(json.dumps({"fetched_at": 1, "names": [], "response": {"success": True, "data": []}}))
    os.utime(old / "00000.json", (1000, 1000))
    fresh = tmp_path / "hot" / "batches"
    fresh.mkdir(parents=True)
    (fresh / "00000.json").write_text(json.dumps({"fetched_at": 5000, "names": [], "response": {"success": True, "data": []}}))
    os.utime(fresh / "00000.json", (5000, 5000))

    def opener(req, timeout=60):
        raise urllib.error.HTTPError(req.full_url, 401, "no", {}, None)
    watch.watch(tmp_path, "K", [], cat, FEES, ["buff163"], ["buff163"], interval=0, opener=opener, sleep=lambda s: None,
                names=names, max_rounds=1, say=lambda s: None, stale_before=2000)
    assert not (old / "00000.json").exists() and (fresh / "00000.json").exists()

    out = tmp_path / "w2"
    said = []

    def ok(req, timeout=60):
        return Resp(json.dumps({"success": True, "data": [], "errorCode": 0}).encode())

    def boom(*a, **k):
        raise ValueError("bad book")
    monkeypatch.setattr(watch, "run", boom)
    r = watch.watch(out, "K", [], cat, FEES, ["buff163"], ["buff163"], interval=0, opener=ok, sleep=lambda s: None,
                    names=names, max_rounds=50, say=said.append)
    assert r["stopped"] == "errors" and r["round"] == 4 and (out / "STOPPED_errors.txt").exists()
    assert sum("求解出错" in x for x in said) == 5 and "ValueError" in (out / "errors.log").read_text()


def _listing_snapshot(folder, ids):
    name = "In | A (Field-Tested)"
    d = folder / "items"
    d.mkdir(exist_ok=True)
    rows = [{"id": i, "float": 0.2000000001, "price": 5, "name": name} for i in ids]
    doc = {"name": name, "source": "c5", "fetched_at": 100, "listings": rows, "meta": {"total": len(ids)}}
    (d / "a.json").write_text(json.dumps(doc), encoding="utf-8")
    return listings.load(folder)


def _listing_group(rows):
    cat, book = _fixture()
    return build_groups(cat, book, ["c5game"], ["buff163"], FEES, listings=rows, band_offers=False)[0]


def test_overlapping_pages_cannot_manufacture_a_tenth_unit(tmp_path):
    rows = _listing_snapshot(tmp_path, [*range(9), "0"])
    assert not _listing_group(rows).solve()
    assert len(rows) == 9
    assert all(r["covers"] is None for r in rows)  # ten entries did not establish full market coverage
    assert _listing_group(_listing_snapshot(tmp_path, range(10))).solve()


def test_export_reimport_plus_folder_preserves_depth_and_coverage(tmp_path):
    from pycson_scan.solve import read_listings
    rows = _listing_snapshot(tmp_path, range(9))
    csv_path = tmp_path / "listings.csv"
    assert listings.export_csv(tmp_path, csv_path) == 9
    imported = read_listings(csv_path)
    for merged in (imported + rows, rows + imported):
        assert not _listing_group(merged).solve()
        cat, book = _fixture()
        g = build_groups(cat, book, ["c5game"], ["buff163"], FEES, listings=merged)[0]
        assert not any(o.skin == "In | A" and o.label == "FT 档@c5game" for o in g.offers)


def test_different_platforms_and_free_text_are_independent(tmp_path):
    rows = _listing_snapshot(tmp_path, range(9))
    assert _listing_group(rows + [dict(rows[0], src="csfloat#0")]).solve()
    assert _listing_group([dict(rows[0], src="manual") for _ in range(10)]).solve()
    assert not _listing_group(rows + [dict(rows[0], src=" C5#0 ")]).solve()


def test_missing_market_identity_does_not_count_as_stock(tmp_path):
    import pytest
    with pytest.warns(UserWarning, match="missing listing ID"):
        rows = _listing_snapshot(tmp_path, [*range(9), None, "", "None", "  ", "null"])
    assert len(rows) == 9
    with pytest.warns(UserWarning, match="missing listing ID"):
        assert not _listing_group(rows + [dict(rows[0], src="csfloat#None")]).solve()


def test_conflicting_listing_fails_before_optimisation(tmp_path):
    import pytest
    rows = _listing_snapshot(tmp_path, range(9))
    for change in ({"price": 4}, {"float": 0.22}, {"stattrak": True}, {"souvenir": True}, {"skin": "In | B"}):
        conflict = dict(rows[0], **change)
        for merged in (rows + [conflict], [conflict] + rows):
            with pytest.raises(ValueError, match="conflicting listing c5#0"):
                _listing_group(merged)


def test_snapshot_files_share_one_listing_namespace(tmp_path):
    import pytest
    _listing_snapshot(tmp_path, range(9))
    item = tmp_path / "items" / "a.json"
    doc = json.loads(item.read_text(encoding="utf-8"))
    doc["fetched_at"] = 200
    other = item.with_name("b.json")
    other.write_text(json.dumps(doc), encoding="utf-8")
    merged = listings.load(tmp_path)
    assert len(merged) == 9 and all(r["fetched_at"] == 200 for r in merged)
    doc["listings"][0]["price"] = 4
    other.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(ValueError, match="conflicting listing c5#0"):
        listings.load(tmp_path)
    assert len(listings.load(tmp_path, max_age_s=50, now=lambda: 210)) == 9


def test_watch_failed_refresh_is_visible_and_not_a_new_signal(tmp_path):
    cat, book = _fixture(in_a_ft=4)
    names = sorted(book.prices)
    base = tmp_path / "base" / "batches"
    base.mkdir(parents=True)
    data = [{"marketHashName": n, "dataList": [{"platform": "BUFF", "sellPrice": float(book.ask(n, "buff163")),
                                                "sellCount": 50}]} for n in names]
    (base / "0.json").write_text(json.dumps({"fetched_at": 1, "names": names,
                                            "response": {"success": True, "data": data}}), encoding="utf-8")
    out, led = tmp_path / "watch", tmp_path / "ledger"
    def fail(req, timeout=60):
        raise TimeoutError()
    watch.watch(out, "offline", [str(base.parent)], cat, FEES, ["buff163"], ["buff163"], max_rounds=1,
                sweep_per_round=1, interval=0, workers=1, opener=fail, ledger=led, names=names,
                filters={"min_cost": 0, "allow_stattrak": False})
    for file in ("LIVE.txt", "LIVE.html"):
        assert "刷新失败" in (out / file).read_text(encoding="utf-8")
    assert not (out / "events.log").exists()
    assert not ledger._read(led / "signals.jsonl")


def test_watch_ignores_old_cheap_hot_quote_and_reacts_to_new_drop(tmp_path):
    """A stale price of 4 cannot create a signal. A fresh 4 can. Zero stock removes it."""
    cat, book = _fixture()
    x = "In | A (Field-Tested)"
    names = sorted(book.prices)
    base, out = tmp_path / "base", tmp_path / "watch"

    def snapshot(folder, stamp, prices):
        batches = folder / "batches"
        batches.mkdir(parents=True, exist_ok=True)
        data = [{"marketHashName": name, "dataList": [
            {"platform": "BUFF", "sellPrice": price, "sellCount": 50 if price else 0,
             "biddingPrice": round(0.97 * price, 2) if price else 0, "biddingCount": 5 if price else 0}]}
                for name, price in prices.items()]
        doc = {"fetched_at": stamp, "names": list(prices), "response": {"success": True, "data": data}}
        (batches / "00000.json").write_text(json.dumps(doc), encoding="utf-8")

    snapshot(base, 100, {n: float(book.ask(n, "buff163")) for n in names})
    snapshot(out / "hot", 200, {x: 4})
    for i, (price, expected) in enumerate([(10, False), (4, True), (None, False)], 1):
        snapshot(out / "sweep", 300 + i, {x: price})
        watch.watch(out, "offline", [str(base)], cat, FEES, ["buff163"], ["buff163"],
                    sweep_per_round=0, workers=1, max_rounds=i, names=[], say=lambda s: None,
                    filters={"min_cost": 0, "allow_stattrak": False})
        text = (out / "LIVE.txt").read_text(encoding="utf-8")
        assert "仅回放本地快照" in text and not (out / "events.log").exists()
        print(f"sweep={price}, stale hot=4, In | A FT on board={('In | A [FT 档@' in text)}")
        assert ("In | A [FT 档@" in text) == expected
