"""Cross-check tool (v0.4.1): fetch with a fake opener, compare two price books."""
import io
import json
import urllib.error
from decimal import Decimal as D

from pycson_scan.crosscheck import compare, fetch
from pycson_scan.prices import PriceBook


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_fetch_saves_and_never_echoes_key(tmp_path):
    seen = {}

    def opener(req, timeout):
        seen["key"] = req.headers.get("X-api-key")
        return _Resp(json.dumps({"timestamp": 1, "items": {"A (Field-Tested)": {"youpin": {"price_rmb": 5}}}}).encode())

    r = fetch("SECRET", tmp_path / "c.json", opener=opener)
    assert r["ok"] and r["items"] == 1 and seen["key"] == "SECRET"
    assert "SECRET" not in json.dumps(r) and (tmp_path / "c.json").exists()


def test_fetch_http_error(tmp_path):
    def opener(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, io.BytesIO(b'{"error":"bad key"}'))

    r = fetch("K", tmp_path / "c.json", opener=opener)
    assert not r["ok"] and r["http"] == 401 and "bad key" in r["body_head"]


def test_compare_stats():
    s = PriceBook({"A": {"youpin": D("10")}, "B": {"youpin": D("20")}, "C": {"buff163": D("5")}}, "s", "x", False)
    c = PriceBook({"A": {"youpin": D("10")}, "B": {"youpin": D("25")}, "C": {"buff163": D("5.05")}}, "c", "y", False)
    summ, worst = compare(s, c)
    assert summ["youpin"]["shared_items"] == 2 and summ["youpin"]["within_2pct"] == 0.5
    assert summ["buff163"]["within_2pct"] == 1.0 and summ["c5game"]["shared_items"] == 0
    assert worst[0][2] == "B" and abs(worst[0][0] - 0.2) < 1e-9
