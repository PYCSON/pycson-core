import io
import json
import urllib.error
from decimal import Decimal as D
from pathlib import Path

from pycson_scan import steamdt
from pycson_scan.catalog import load_catalog

ROOT = Path(__file__).resolve().parent.parent


class FakeResp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False


def make_opener(plan):
    """plan: list of 'ok' | 'ratelimit' | 'auth'; returns opener recording calls."""
    calls = []
    def opener(req, timeout=60):
        body = json.loads(req.data.decode())
        calls.append(body["marketHashNames"])
        assert req.headers["Authorization"] == "Bearer K"
        kind = plan.pop(0) if plan else "ok"
        if kind == "auth":
            raise urllib.error.HTTPError(req.full_url, 401, "unauth", {}, None)
        if kind == "ratelimit":
            return FakeResp(json.dumps({"success": False, "errorCode": 4005, "errorMsg": "too fast"}).encode())
        data = [{"marketHashName": n, "dataList": [
            {"platform": "BUFF", "sellPrice": 10.5, "sellCount": 7, "biddingPrice": 9.8, "biddingCount": 3, "updateTime": 1},
            {"platform": "YOUPIN", "sellPrice": 10.2, "sellCount": 4, "biddingPrice": 0, "biddingCount": 0, "updateTime": 1},
            {"platform": "WEIRD", "sellPrice": 1, "sellCount": 1}]} for n in body["marketHashNames"]]
        return FakeResp(json.dumps({"success": True, "data": data, "errorCode": 0}).encode())
    return opener, calls


def test_universe_size_reasonable():
    names = steamdt.universe(load_catalog(ROOT / "data" / "bymykel_skins_376d8bd.json"))
    assert 5000 < len(names) < 20000 and len(set(names)) == len(names)


def test_collect_resume_ratelimit_and_load(tmp_path):
    names = [f"Item {i} (Field-Tested)" for i in range(250)]
    opener, calls = make_opener(["ok", "ratelimit", "ok"])
    st = steamdt.collect(tmp_path, "K", names, opener=opener, sleep=lambda s: None, max_batches=2)
    assert st["done"] == 2 and st["errors"] == 1 and len(calls) == 3
    opener2, calls2 = make_opener([])
    st2 = steamdt.collect(tmp_path, "K", names, opener=opener2, sleep=lambda s: None)
    assert st2["done"] == 3 and len(calls2) == 1 and (tmp_path / "DONE.txt").exists()   # resumed: only batch 3
    book = steamdt.load(tmp_path)
    n = "Item 0 (Field-Tested)"
    assert book.ask(n, "buff163") == D("10.5") and book.bid(n, "buff163") == D("9.8")
    assert book.ask(n, "youpin") == D("10.2") and book.bid(n, "youpin") is None   # zero bid ignored
    assert book.sell_count(n, "buff163") == 7 and book.bid_count(n, "buff163") == 3
    assert "weird" not in {m.lower() for m in book.markets()}


def test_collect_stops_on_auth_error(tmp_path):
    opener, calls = make_opener(["auth"])
    st = steamdt.collect(tmp_path, "K", ["A (Field-Tested)"], opener=opener, sleep=lambda s: None)
    assert st["done"] == 0 and (tmp_path / "STOPPED_auth.txt").exists() and len(calls) == 1
