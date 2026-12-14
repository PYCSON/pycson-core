"""Reference model for PYCSON Trade-Up Engine Contract v0.2.1 candidate (sandbox prototype, NOT repo code).

Changes vs tradeup_ref_v0_2.py (sha 00596e85...), driven by GPT review 2026-10-23b:
  RNEW-1 money/fee inputs: Decimal only, finite; prices >= 0; input_cost > 0; 0 <= fee_rate < 1.
  RNEW-2 output skins must have min_float < max_float (fixed-float outputs rejected, contract E2-4).
  RNEW-3 pools validated: every pool member belongs to that pool's collection and is exactly one
         rarity tier above the inputs; inputs at the top TEN_TO_ONE tier are rejected.
  RNEW-4 pool validation runs inside the public probabilities() as well, not only evaluate().
  RNEW-5 fixed Decimal context (prec 28, ROUND_HALF_EVEN) independent of the caller; order-independent
         float sums (math.fsum); results carry a calculation_manifest with input digests.
  CNEW-1 fields renamed: expected_proceeds_before_fees / expected_net_proceeds / ev_net (no 'ev_gross').
  CNEW-3 a Skin may declare several collections (tuple); more than one -> MULTI_COLLECTION_INPUT_UNSUPPORTED.
Still a prototype: one flat output-side fee_rate; no currency/FX; no price_basis handling (the caller is
assumed to pass comparable SELLER_RECEIVES-convertible quotes); double floats; no FIVE_COVERT_TO_GOLD.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from fractions import Fraction
from itertools import product

FLOAT_MODELS = ("FLOAT_RAW_AVERAGE_V1", "FLOAT_NORMALIZED_V2")
PROB_MODELS = ("PROB_POOLED_V1", "PROB_COLLECTION_SHARE_V2")
WEARS = (("FN", 0.0, 0.07), ("MW", 0.07, 0.15), ("FT", 0.15, 0.38), ("WW", 0.38, 0.45), ("BS", 0.45, 1.0))
BOUNDARIES = (0.07, 0.15, 0.38, 0.45)
RARITY_ORDER = ("Con", "Ind", "Mil", "Res", "Cla", "Cov")  # consumer .. covert; TEN_TO_ONE tops out at Cla -> Cov
ENGINE_CONTEXT = Context(prec=28, rounding=ROUND_HALF_EVEN)
REF_VERSION = "tradeup_ref_v0_3"


class EngineError(ValueError):
    pass


@dataclass(frozen=True)
class Skin:
    skin_id: str
    rarity: str
    collection: str | tuple[str, ...]
    min_float: float | None
    max_float: float | None


@dataclass(frozen=True)
class Input:
    skin: Skin
    float_value: float
    stattrak: bool = False
    souvenir: bool = False


# ---------- helpers ----------
def _finite(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _dec(x, code: str) -> Decimal:
    if not isinstance(x, Decimal) or not x.is_finite():
        raise EngineError(code)
    return x


def collection_of(skin: Skin) -> str:
    c = skin.collection
    if isinstance(c, tuple):
        if len(c) != 1:
            raise EngineError(("MULTI_COLLECTION_INPUT_UNSUPPORTED:" if c else "CATALOG_INCOMPLETE:") + skin.skin_id)
        c = c[0]
    if not isinstance(c, str) or not c:
        raise EngineError(f"CATALOG_INCOMPLETE:{skin.skin_id}")
    return c


def rarity_index(r: str, sid: str) -> int:
    if r not in RARITY_ORDER:
        raise EngineError(f"RARITY_UNKNOWN:{sid}")
    return RARITY_ORDER.index(r)


def wear_of(x: float) -> str:
    for code, _lo, hi in WEARS:
        if x < hi:
            return code
    return "BS"


def boundary_candidates(skin: Skin, f: float, eps: float) -> list[str]:
    order = [w[0] for w in WEARS]
    cand = {wear_of(f)}
    for k, b in enumerate(BOUNDARIES):
        if abs(f - b) <= eps:
            if skin.min_float < b:
                cand.add(order[k])
            if skin.max_float >= b:
                cand.add(order[k + 1])
    return sorted(cand, key=order.index)


def _check_range(s: Skin) -> None:
    if s.min_float is None or s.max_float is None:
        raise EngineError(f"CATALOG_INCOMPLETE:{s.skin_id}")
    if not (_finite(s.min_float) and _finite(s.max_float)):
        raise EngineError(f"NON_FINITE_FLOAT:{s.skin_id}")
    if not (0.0 <= s.min_float < s.max_float <= 1.0):
        raise EngineError(f"CATALOG_RANGE_INVALID:{s.skin_id}")


# ---------- validation ----------
def check_inputs(inputs: list[Input], contract: str = "TEN_TO_ONE") -> None:
    if contract != "TEN_TO_ONE":
        raise EngineError(f"CONTRACT_NOT_IMPLEMENTED:{contract}")
    if len(inputs) != 10:
        raise EngineError(f"INPUT_COUNT:{len(inputs)}")
    for i in inputs:
        collection_of(i.skin)
        rarity_index(i.skin.rarity, i.skin.skin_id)
    if len({i.skin.rarity for i in inputs}) != 1:
        raise EngineError("RARITY_MISMATCH")
    if rarity_index(inputs[0].skin.rarity, inputs[0].skin.skin_id) >= len(RARITY_ORDER) - 1:
        raise EngineError("NO_NEXT_RARITY")
    if len({i.stattrak for i in inputs}) != 1:
        raise EngineError("STATTRAK_MIXED")
    if any(i.stattrak for i in inputs) and any(i.souvenir for i in inputs):
        raise EngineError("STATTRAK_SOUVENIR_MIX_UNSUPPORTED")
    for i in inputs:
        _check_range(i.skin)
        if not _finite(i.float_value):
            raise EngineError(f"NON_FINITE_FLOAT:{i.skin.skin_id}")
        if not (i.skin.min_float <= i.float_value <= i.skin.max_float):
            raise EngineError(f"INPUT_FLOAT_OUT_OF_RANGE:{i.skin.skin_id}")


def validate_pools(inputs: list[Input], next_tier: dict[str, list[Skin]]) -> dict[str, Skin]:
    """Pools for the input collections: membership, rarity +1, ranges, unique ids, non-empty."""
    in_cols = {collection_of(i.skin) for i in inputs}
    target = rarity_index(inputs[0].skin.rarity, inputs[0].skin.skin_id) + 1
    outs: dict[str, Skin] = {}
    for c in sorted(in_cols):
        pool = next_tier.get(c, [])
        if not pool:
            raise EngineError(f"INPUT_NO_NEXT_TIER:{c}")
        for s in pool:
            if collection_of(s) != c:
                raise EngineError(f"POOL_COLLECTION_MISMATCH:{s.skin_id}")
            if rarity_index(s.rarity, s.skin_id) != target:
                raise EngineError(f"POOL_RARITY_MISMATCH:{s.skin_id}")
            _check_range(s)
            if s.skin_id in outs:
                raise EngineError(f"DUPLICATE_OUTPUT_ID:{s.skin_id}")
            outs[s.skin_id] = s
    return outs


def check_money(prices: dict, input_cost, fee_rate) -> None:
    _dec(input_cost, "INPUT_COST_INVALID")
    if input_cost <= 0:
        raise EngineError("INPUT_COST_INVALID")
    _dec(fee_rate, "FEE_RATE_INVALID")
    if not (Decimal(0) <= fee_rate < Decimal(1)):
        raise EngineError("FEE_RATE_INVALID")
    for sid, by_wear in prices.items():
        for w, p in by_wear.items():
            _dec(p, f"PRICE_INVALID:{sid}:{w}")
            if p < 0:
                raise EngineError(f"PRICE_INVALID:{sid}:{w}")


def check_eps(eps) -> None:
    if eps is None:
        raise EngineError("BOUNDARY_EPSILON_NOT_CONFIGURED")
    if not (_finite(eps) and 0 <= eps < 0.035):
        raise EngineError("BOUNDARY_EPSILON_INVALID")


# ---------- math ----------
def avg_input(inputs: list[Input], model: str) -> float:
    if model == "FLOAT_RAW_AVERAGE_V1":
        return math.fsum(i.float_value for i in inputs) / len(inputs)
    if model == "FLOAT_NORMALIZED_V2":
        return math.fsum((i.float_value - i.skin.min_float) / (i.skin.max_float - i.skin.min_float) for i in inputs) / len(inputs)
    raise EngineError(f"UNKNOWN_FLOAT_MODEL:{model}")


def output_float(inputs: list[Input], out: Skin, model: str) -> float:
    f = out.min_float + avg_input(inputs, model) * (out.max_float - out.min_float)
    if not (out.min_float - 1e-12 <= f <= out.max_float + 1e-12):
        raise EngineError(f"OUTPUT_FLOAT_OUT_OF_RANGE:{out.skin_id}")
    return f


def probabilities(inputs: list[Input], next_tier: dict[str, list[Skin]], model: str) -> dict[str, Fraction]:
    check_inputs(inputs)
    validate_pools(inputs, next_tier)  # RNEW-4: guards apply on the public API too
    counts: dict[str, int] = {}
    for i in inputs:
        c = collection_of(i.skin)
        counts[c] = counts.get(c, 0) + 1
    pools = {c: next_tier[c] for c in counts}
    if model == "PROB_COLLECTION_SHARE_V2":
        total = sum(counts.values())
        probs = {s.skin_id: Fraction(k, total) / len(pools[c]) for c, k in counts.items() for s in pools[c]}
    elif model == "PROB_POOLED_V1":
        tickets = {s.skin_id: counts[c] for c in counts for s in pools[c]}
        total = sum(tickets.values())
        probs = {sid: Fraction(t, total) for sid, t in tickets.items()}
    else:
        raise EngineError(f"UNKNOWN_PROB_MODEL:{model}")
    assert_probability_sum(probs)
    return probs


def assert_probability_sum(probs: dict[str, Fraction]) -> None:
    if not probs or any(p <= 0 for p in probs.values()) or sum(probs.values()) != 1:
        raise EngineError("PROBABILITY_SUM_INVALID")


def _fdec(p: Fraction) -> Decimal:
    return Decimal(p.numerator) / Decimal(p.denominator)


def value_of(out: Skin, f: float, prices: dict, eps: float, fee_rate: Decimal):
    nominal = wear_of(f)
    cand = boundary_candidates(out, f, eps)
    flags = [f"WEAR_BOUNDARY_RISK:{out.skin_id}"] if len(cand) > 1 else []
    pairs = []
    for w in cand:
        p = prices.get(out.skin_id, {}).get(w)
        if p is None:
            flags.append(f"PRICE_MISSING:{out.skin_id}:{w}")
            return None, None, nominal, cand, flags
        pairs.append((p * (1 - fee_rate), p))
    net, pre = min(pairs)  # min by net proceeds; pre-fee price reported for the same wear
    return net, pre, nominal, cand, flags


def _digest(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def evaluate(inputs, next_tier, prices, input_cost: Decimal, fee_rate: Decimal = Decimal("0"),
             eps: float | None = 1e-6):
    """QUOTED_EV only. prices: {skin_id: {wear: Decimal}} = comparable pre-fee sale quotes."""
    check_inputs(inputs)
    outs = validate_pools(inputs, next_tier)
    check_money(prices, input_cost, fee_rate)
    check_eps(eps)
    with localcontext(ENGINE_CONTEXT):
        combos = {}
        for fm, pm in product(FLOAT_MODELS, PROB_MODELS):
            probs = probabilities(inputs, next_tier, pm)
            rows, complete = [], True
            for sid in sorted(probs):
                f = output_float(inputs, outs[sid], fm)
                net, pre, nominal, cand, flags = value_of(outs[sid], f, prices, eps, fee_rate)
                rows.append({"skin_id": sid, "p": probs[sid], "float": f, "nominal_wear": nominal,
                             "valuation_wears": cand, "net_value": net, "pre_fee_value": pre, "flags": flags})
                complete &= net is not None
            if complete:
                proceeds_pre = sum((_fdec(r["p"]) * r["pre_fee_value"] for r in rows), Decimal(0))
                proceeds_net = sum((_fdec(r["p"]) * r["net_value"] for r in rows), Decimal(0))
                ev_net = proceeds_net - input_cost
                res = {"status": "COMPLETE", "expected_proceeds_before_fees": proceeds_pre,
                       "expected_net_proceeds": proceeds_net, "ev_net": ev_net, "roi": ev_net / input_cost,
                       "p_profit": sum((r["p"] for r in rows if r["net_value"] - input_cost > 0), Fraction(0))}
            else:
                res = {"status": "UNKNOWN", "expected_proceeds_before_fees": None, "expected_net_proceeds": None,
                       "ev_net": None, "roi": None, "p_profit": None}
            res["rows"] = rows
            combos[(fm, pm)] = res
        if all(c["status"] == "COMPLETE" for c in combos.values()):
            bound = {"status": "COMPLETE", "ev_net": min(c["ev_net"] for c in combos.values())}
        else:
            bound = {"status": "UNKNOWN", "ev_net": None}
    canon_inputs = sorted((i.skin.skin_id, repr(i.float_value), i.stattrak, i.souvenir) for i in inputs)
    canon_pools = sorted((c, s.skin_id, s.rarity, repr(s.min_float), repr(s.max_float))
                         for c, pool in next_tier.items() for s in pool)
    canon_prices = sorted((sid, w, str(p)) for sid, d in prices.items() for w, p in d.items())
    manifest = {"ref_version": REF_VERSION, "float_models": FLOAT_MODELS, "prob_models": PROB_MODELS,
                "decimal_context": "prec=28,ROUND_HALF_EVEN", "float_type": "IEEE754_double",
                "boundary_epsilon": repr(eps), "fee_rate": str(fee_rate), "input_cost": str(input_cost),
                "inputs_digest": _digest(canon_inputs), "pools_digest": _digest(canon_pools),
                "prices_digest": _digest(canon_prices)}
    return {"label": "QUOTED_EV", "combos": combos, "conservative_bound": bound, "calculation_manifest": manifest}


def serialize(result) -> str:
    """Canonical text form: Decimal as str, Fraction as p/q, combo keys joined with '+'."""
    def conv(x):
        if isinstance(x, dict):
            return {("+".join(k) if isinstance(k, tuple) else k): conv(v) for k, v in x.items()}
        if isinstance(x, (list, tuple)):
            return [conv(v) for v in x]
        if isinstance(x, Decimal):
            return str(x)
        if isinstance(x, Fraction):
            return f"{x.numerator}/{x.denominator}"
        if isinstance(x, float):
            return repr(x)
        return x
    return json.dumps(conv(result), sort_keys=True, separators=(",", ":"))
