"""Price book: parses a saved CSPriceAPI `GET /v1/prices/latest` JSON file, or builds clearly-labelled mock prices.

The scanner never calls the network itself. The user downloads the JSON on his own machine with his own key
(see README), so the key never passes through the chat or this code.
"""
from __future__ import annotations

import hashlib
import json
import random
from decimal import Decimal, InvalidOperation
from pathlib import Path

CURRENCY = {"youpin": "CNY", "buff163": "CNY", "c5game": "CNY", "ecosteam": "CNY", "steam": "USD",
            "csfloat": "USD", "skinport": "EUR"}


class PriceBook:
    def __init__(self, prices: dict[str, dict[str, Decimal]], source: str, sha256: str, mock: bool,
                 bids: dict | None = None, sell_counts: dict | None = None, bid_counts: dict | None = None):
        self.prices = prices          # market_hash_name -> {market: Decimal lowest ask, native currency}
        self.bids = bids or {}        # market_hash_name -> {market: Decimal highest buy order}
        self.sell_counts = sell_counts or {}   # market_hash_name -> {market: int listings}
        self.bid_counts = bid_counts or {}     # market_hash_name -> {market: int buy orders}
        self.source, self.sha256, self.mock = source, sha256, mock

    def ask(self, mhn: str, market: str) -> Decimal | None:
        return self.prices.get(mhn, {}).get(market)

    def bid(self, mhn: str, market: str) -> Decimal | None:
        return self.bids.get(mhn, {}).get(market)

    def sell_count(self, mhn: str, market: str) -> int | None:
        return self.sell_counts.get(mhn, {}).get(market)

    def bid_count(self, mhn: str, market: str) -> int | None:
        return self.bid_counts.get(mhn, {}).get(market)

    def markets(self) -> set[str]:
        return {m for d in self.prices.values() for m in d}


def _dec(v) -> Decimal | None:
    if v is None:
        return None
    try:
        d = Decimal(str(v))
    except InvalidOperation:
        return None
    return d if d.is_finite() and d > 0 else None


def load_cspriceapi_latest(path: str | Path) -> PriceBook:
    raw = Path(path).read_bytes()
    doc = json.loads(raw)
    out: dict[str, dict[str, Decimal]] = {}
    counts: dict[str, dict[str, int]] = {}
    for mhn, item in (doc.get("items") or {}).items():
        for market, obj in item.items():
            if not isinstance(obj, dict):
                continue
            if market == "youpin":
                p = _dec(obj.get("price_rmb"))
            elif market == "csfloat":
                p = _dec(obj.get("price"))
                p = p / 100 if p is not None else None   # docs: CSFloat prices in US cents
            else:
                p = _dec(obj.get("price"))
            if p is not None:
                out.setdefault(mhn, {})[market] = p
                if isinstance(obj.get("count"), int):
                    counts.setdefault(mhn, {})[market] = obj["count"]
    return PriceBook(out, f"cspriceapi:{doc.get('timestamp')}", hashlib.sha256(raw).hexdigest(), mock=False,
                     sell_counts=counts)


TIER_BASE = {"Con": 0.4, "Ind": 1.2, "Mil": 4.0, "Res": 18.0, "Cla": 80.0, "Cov": 400.0}  # CNY, invented
WEAR_MULT = {"FN": 2.2, "MW": 1.35, "FT": 1.0, "WW": 0.92, "BS": 0.85}                      # invented


def mock_pricebook(catalog, markets=("buff163", "youpin"), seed: int = 7, specials=None) -> PriceBook:
    """Synthetic prices for pipeline testing ONLY. Not market data."""
    rng = random.Random(seed)
    out: dict[str, dict[str, Decimal]] = {}
    bids: dict[str, dict[str, Decimal]] = {}
    sc: dict[str, dict[str, int]] = {}
    bc: dict[str, dict[str, int]] = {}
    for k in specials or []:
        base = 2500 * rng.lognormvariate(0, 0.6)
        for mhn in k.market_hash_names():
            w = mhn.rsplit("(", 1)[-1].rstrip(")") if "(" in mhn else "Field-Tested"
            mult = {"Factory New": 1.6, "Minimal Wear": 1.2, "Field-Tested": 1.0, "Well-Worn": 0.95,
                    "Battle-Scarred": 0.9}.get(w, 1.0) * (1.3 if "StatTrak" in mhn else 1.0)
            for m in markets:
                a = Decimal(str(round(base * mult * rng.uniform(0.97, 1.03), 2)))
                out.setdefault(mhn, {})[m] = a
                bids.setdefault(mhn, {})[m] = Decimal(str(round(float(a) * rng.uniform(0.9, 0.97), 2)))
                sc.setdefault(mhn, {})[m] = rng.randint(0, 30)
                bc.setdefault(mhn, {})[m] = rng.randint(0, 10)
    for s in catalog.skins:
        base = TIER_BASE[s.tier] * rng.lognormvariate(0, 0.8)
        for w in s.wears():
            variants = [(False, False, 1.0)] + ([(True, False, 2.5)] if s.stattrak else []) \
                + ([(False, True, rng.uniform(0.6, 3.0))] if s.souvenir else [])
            for st, sv, mult in variants:
                p = base * WEAR_MULT[w] * mult
                for m in markets:
                    q = p * rng.uniform(0.95, 1.05)
                    mhn = s.market_hash_name(w, st, sv)
                    a = Decimal(str(round(max(q, 0.03), 2)))
                    out.setdefault(mhn, {})[m] = a
                    bids.setdefault(mhn, {})[m] = Decimal(str(round(float(a) * rng.uniform(0.90, 0.98), 2)))
                    sc.setdefault(mhn, {})[m] = rng.randint(0, 200)
                    bc.setdefault(mhn, {})[m] = rng.randint(0, 50)
    blob = json.dumps(sorted((k, sorted((m, str(v)) for m, v in d.items())) for k, d in out.items())).encode()
    return PriceBook(out, f"MOCK(seed={seed})", hashlib.sha256(blob).hexdigest(), mock=True,
                     bids=bids, sell_counts=sc, bid_counts=bc)
