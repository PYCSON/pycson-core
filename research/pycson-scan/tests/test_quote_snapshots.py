"""Collector, price-book and watcher regressions using synthetic batches only."""
import itertools
import json

import pytest

from pycson_scan import steamdt


def batch(path, when, rows, *, index=0, success=True, names=None):
    directory = path / "batches"
    directory.mkdir(parents=True, exist_ok=True)
    doc = {"fetched_at": when, "names": ["X"] if names is None else names,
           "response": {"success": success, "data": [{"marketHashName": "X", "dataList": rows}]}}
    f = directory / f"{index:05d}.json"
    f.write_text(json.dumps(doc), encoding="utf-8")
    return f


def ask(price, **fields):
    return {"platform": "BUFF", "sellPrice": price, **fields}


def test_snapshot_permutations_and_independent_markets(tmp_path):
    base, sweep, hot = (tmp_path / x for x in ("base", "sweep", "hot"))
    batch(base, 100, [ask(10), ask(12, platform="C5")])
    batch(sweep, 300, [ask(30)])
    batch(hot, 200, [ask(20, biddingPrice=19, sellCount=2, biddingCount=1)])
    for order in itertools.permutations([base, sweep, hot]):
        book = steamdt.load_many(order)
        assert book.ask("X", "buff163") == 30
        assert book.ask("X", "c5game") == 12
        assert book.sell_count("X", "buff163") is None
        assert book.bid("X", "buff163") is None and book.bid_count("X", "buff163") is None


def test_same_folder_batch_index_does_not_imply_recency(tmp_path):
    batch(tmp_path, 300, [ask(30)])
    batch(tmp_path, 200, [ask(20)], index=1)
    assert steamdt.load(tmp_path).ask("X", "buff163") == 30


def test_zero_stock_removes_old_quotes_and_counts(tmp_path):
    base, fresh = tmp_path / "base", tmp_path / "fresh"
    batch(base, 10, [ask(10, sellCount=5, biddingPrice=9, biddingCount=3)])
    for price in (None, 0, 12):
        batch(fresh, 20, [ask(price, sellCount=0)])
        for order in ([base, fresh], [fresh, base]):
            book = steamdt.load_many(order)
            assert book.ask("X", "buff163") is None and book.bid("X", "buff163") is None
            assert book.sell_count("X", "buff163") == 0 and book.bid_count("X", "buff163") is None


def test_failed_response_and_omitted_market_are_not_delistings(tmp_path):
    batch(tmp_path, 10, [ask(10)])
    batch(tmp_path, 20, [ask(99)], index=1, success=False)
    batch(tmp_path, 30, [ask(3, platform="C5")], index=2)
    book = steamdt.load(tmp_path)
    assert book.ask("X", "buff163") == 10 and book.ask("X", "c5game") == 3


def test_legacy_records_cannot_override_timestamped_quotes(tmp_path):
    batch(tmp_path, 12, [ask(10)])
    batch(tmp_path, None, [ask(99)], index=1)
    assert steamdt.load(tmp_path).ask("X", "buff163") == 10


def test_equal_time_conflict_is_unavailable_until_next_observation(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    batch(a, 10, [ask(10)])
    batch(b, 10, [ask(11)])
    for order in ([a, b], [b, a]):
        book = steamdt.load_many(order)
        assert book.ask("X", "buff163") is None and book.quote_conflicts == 1
    batch(b, 11, [ask(12)], index=1)
    book = steamdt.load_many([b, a])
    assert book.ask("X", "buff163") == 12 and book.quote_conflicts == 0


def offline(*args, **kwargs):
    pytest.fail("unexpected network request")


def test_changed_universe_rejected_before_overwriting_original(tmp_path):
    original = batch(tmp_path, 10, [ask(10)])
    universe = tmp_path / "universe.json"
    universe.write_text('["X"]', encoding="utf-8")
    marker = tmp_path / "DONE.txt"
    marker.write_text("original", encoding="utf-8")
    with pytest.raises(ValueError, match="universe"):
        steamdt.collect(tmp_path, "offline", ["Y"], opener=offline)
    assert json.loads(universe.read_text()) == ["X"] and marker.read_text() == "original"
    assert json.loads(original.read_text())["names"] == ["X"]


def test_wrong_failed_or_extra_batches_do_not_allow_resume(tmp_path):
    for index, success, names in [(0, True, ["Y"]), (0, False, ["X"]), (1, True, ["X"])]:
        folder = tmp_path / f"{index}-{success}"
        batch(folder, 10, [], index=index, success=success, names=names)
        with pytest.raises(ValueError, match="batch"):
            steamdt.collect(folder, "offline", ["X"], opener=offline, max_batches=0)
        assert not (folder / "DONE.txt").exists()


def test_partial_run_removes_obsolete_completion_marker(tmp_path):
    marker = tmp_path / "DONE.txt"
    marker.write_text("original", encoding="utf-8")
    st = steamdt.collect(tmp_path, "offline", ["X"], opener=offline, max_batches=0)
    assert st["done"] == 0 and not marker.exists()
