"""Exact expected value of one CS2 trade-up contract (ten inputs, one output).

Rules implemented (the ones in force since the October 2025 game update):

  - Ten inputs of one rarity, all StatTrak or none.
  - Every input is one ticket for its own collection. An output skin's
    probability is (inputs from its collection / 10) divided by the number of
    next-rarity skins in that collection.
  - Each input float is normalised to its own skin's float range. The ten
    normalised values are averaged and the average is mapped onto the output
    skin's range. The resulting float decides the wear band, and the wear band
    decides which price applies.

The arithmetic is exact. Floats and probabilities are ``Fraction``, money is
``Decimal``, and nothing is rounded before the result is formatted. A missing
price is ``None`` and makes the result incomplete; it is never treated as zero.

The function is pure: no clock, no randomness, no I/O. The same inputs give the
same result, which is what AnalysisRun replay relies on.

Out of scope: choosing the inputs (see the research optimiser under
``research/pycson-scan``), price risk over the trade hold, souvenir inputs and
the five-covert contract.

Standard library only.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import (
    ROUND_HALF_EVEN,
    Context,
    Decimal,
    DivisionByZero,
    Inexact,
    InvalidOperation,
    Overflow,
    localcontext,
)
from fractions import Fraction
from typing import Mapping, Sequence

__all__ = [
    "ENGINE_VERSION",
    "RARITIES",
    "WEAR_BANDS",
    "Outcome",
    "SkinRange",
    "TradeUpError",
    "TradeUpInput",
    "TradeUpResult",
    "evaluate_trade_up",
    "to_decimal",
    "wear_band",
]

ENGINE_VERSION = "tradeup-1"

INPUT_COUNT = 10

# Lowest to highest. A ten-input contract turns one rarity into the next.
RARITIES = ("consumer", "industrial", "mil-spec", "restricted", "classified", "covert")

# (name, exclusive upper bound). The last band also contains 1.
WEAR_BANDS = (
    ("FN", Fraction(7, 100)),
    ("MW", Fraction(15, 100)),
    ("FT", Fraction(38, 100)),
    ("WW", Fraction(45, 100)),
    ("BS", Fraction(1)),
)

DEFAULT_BOUNDARY_MARGIN = Decimal("0.000001")

# Money arithmetic runs in this context whatever the caller's context is. An
# operation that cannot be carried out exactly raises instead of rounding.
_EXACT_CONTEXT = Context(
    prec=80,
    rounding=ROUND_HALF_EVEN,
    traps=[Inexact, InvalidOperation, DivisionByZero, Overflow],
)


class TradeUpError(ValueError):
    """The contract or its reference data is invalid. ``code`` is stable."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


@dataclass(frozen=True, slots=True)
class SkinRange:
    """A catalogue fact: which collection and rarity a skin has, and its float range."""

    skin_id: str
    collection: str
    rarity: str
    min_float: Decimal
    max_float: Decimal


@dataclass(frozen=True, slots=True)
class TradeUpInput:
    skin: SkinRange
    float_value: Decimal
    cost: Decimal
    stattrak: bool = False


@dataclass(frozen=True, slots=True)
class Outcome:
    skin_id: str
    probability: Fraction
    output_float: Fraction
    wear: str
    near_boundary: bool
    sale_price: Decimal | None
    net_value: Decimal | None


@dataclass(frozen=True, slots=True)
class TradeUpResult:
    outcomes: tuple[Outcome, ...]
    total_cost: Decimal
    fee_rate: Decimal
    complete: bool
    expected_net_proceeds: Fraction | None
    expected_profit: Fraction | None
    probability_of_profit: Fraction | None
    worst_case_profit: Decimal | None
    best_case_profit: Decimal | None


def to_decimal(value: Fraction, places: int = 4) -> Decimal:
    """Round an exact result for display (half-even)."""
    quantum = Decimal(1).scaleb(-places)
    scaled = Fraction(value) / Fraction(quantum)
    floor = scaled.numerator // scaled.denominator
    remainder = scaled - floor
    if remainder > Fraction(1, 2) or (remainder == Fraction(1, 2) and floor % 2 == 1):
        floor += 1
    return (Decimal(floor) * quantum).quantize(quantum, rounding=ROUND_HALF_EVEN)


def wear_band(float_value: Fraction) -> str:
    for name, upper in WEAR_BANDS[:-1]:
        if float_value < upper:
            return name
    return WEAR_BANDS[-1][0]


def _exact(value: object, code: str, detail: str) -> Fraction:
    if not isinstance(value, Decimal) or not value.is_finite():
        raise TradeUpError(code, detail)
    return Fraction(value)


def _check_range(skin: SkinRange) -> tuple[Fraction, Fraction]:
    low = _exact(skin.min_float, "FLOAT_RANGE_INVALID", skin.skin_id)
    high = _exact(skin.max_float, "FLOAT_RANGE_INVALID", skin.skin_id)
    if not (0 <= low < high <= 1):
        raise TradeUpError("FLOAT_RANGE_INVALID", skin.skin_id)
    return low, high


def _rarity_index(skin: SkinRange) -> int:
    if skin.rarity not in RARITIES:
        raise TradeUpError("RARITY_UNKNOWN", skin.skin_id)
    return RARITIES.index(skin.rarity)


def _candidate_wears(
    output_float: Fraction, low: Fraction, high: Fraction, margin: Fraction
) -> tuple[str, ...]:
    """The nominal wear band, plus its neighbour when the float sits on a threshold.

    The game computes floats in binary floating point, so an exact result
    within ``margin`` of a threshold could land on either side. Both bands are
    then returned and the caller values the outcome at the lower of the two.
    """
    names = [name for name, _ in WEAR_BANDS]
    candidates = {wear_band(output_float)}
    for index, (_, threshold) in enumerate(WEAR_BANDS[:-1]):
        if abs(output_float - threshold) <= margin:
            if low < threshold:
                candidates.add(names[index])
            if high >= threshold:
                candidates.add(names[index + 1])
    return tuple(sorted(candidates, key=names.index))


def evaluate_trade_up(
    inputs: Sequence[TradeUpInput],
    outputs_by_collection: Mapping[str, Sequence[SkinRange]],
    sale_prices: Mapping[tuple[str, str], Decimal],
    *,
    fee_rate: Decimal = Decimal("0"),
    boundary_margin: Decimal = DEFAULT_BOUNDARY_MARGIN,
) -> TradeUpResult:
    """Evaluate one contract.

    ``sale_prices`` maps ``(skin_id, wear)`` to the price the output would sell
    for, before the seller's fee. ``fee_rate`` is that fee as a fraction.
    """
    try:
        with localcontext(_EXACT_CONTEXT):
            return _evaluate(inputs, outputs_by_collection, sale_prices, fee_rate, boundary_margin)
    except Inexact as exc:
        raise TradeUpError(
            "PRECISION_EXCEEDED", "a money value needs more than 80 significant digits"
        ) from exc


def _evaluate(
    inputs: Sequence[TradeUpInput],
    outputs_by_collection: Mapping[str, Sequence[SkinRange]],
    sale_prices: Mapping[tuple[str, str], Decimal],
    fee_rate: Decimal,
    boundary_margin: Decimal,
) -> TradeUpResult:
    if len(inputs) != INPUT_COUNT:
        raise TradeUpError("INPUT_COUNT", str(len(inputs)))
    if len({item.stattrak for item in inputs}) != 1:
        raise TradeUpError("STATTRAK_MIXED")
    input_rarities = {_rarity_index(item.skin) for item in inputs}
    if len(input_rarities) != 1:
        raise TradeUpError("RARITY_MISMATCH")
    input_rarity = input_rarities.pop()
    if input_rarity >= len(RARITIES) - 1:
        raise TradeUpError("NO_NEXT_RARITY", RARITIES[input_rarity])

    fee = _exact(fee_rate, "FEE_RATE_INVALID", str(fee_rate))
    if not (0 <= fee < 1):
        raise TradeUpError("FEE_RATE_INVALID", str(fee_rate))
    margin = _exact(boundary_margin, "BOUNDARY_MARGIN_INVALID", str(boundary_margin))
    if not (0 <= margin < Fraction(35, 1000)):
        raise TradeUpError("BOUNDARY_MARGIN_INVALID", str(boundary_margin))

    total_cost = Decimal(0)
    normalised_sum = Fraction(0)
    tickets: dict[str, int] = {}
    for item in inputs:
        low, high = _check_range(item.skin)
        value = _exact(item.float_value, "INPUT_FLOAT_INVALID", item.skin.skin_id)
        if not (low <= value <= high):
            raise TradeUpError("INPUT_FLOAT_OUT_OF_RANGE", item.skin.skin_id)
        if not isinstance(item.cost, Decimal) or not item.cost.is_finite() or item.cost < 0:
            raise TradeUpError("COST_INVALID", item.skin.skin_id)
        total_cost += item.cost
        normalised_sum += (value - low) / (high - low)
        if not isinstance(item.skin.collection, str) or item.skin.collection == "":
            raise TradeUpError("COLLECTION_MISSING", item.skin.skin_id)
        tickets[item.skin.collection] = tickets.get(item.skin.collection, 0) + 1
    average = normalised_sum / INPUT_COUNT

    for key, price in sale_prices.items():
        if not isinstance(price, Decimal) or not price.is_finite() or price < 0:
            raise TradeUpError("PRICE_INVALID", f"{key[0]} {key[1]}")

    seen: set[str] = set()
    outcomes: list[Outcome] = []
    for collection in sorted(tickets):
        pool = outputs_by_collection.get(collection, ())
        if len(pool) == 0:
            raise TradeUpError("NO_OUTPUT_POOL", collection)
        share = Fraction(tickets[collection], INPUT_COUNT) / len(pool)
        for skin in pool:
            if skin.collection != collection:
                raise TradeUpError("POOL_COLLECTION_MISMATCH", skin.skin_id)
            if _rarity_index(skin) != input_rarity + 1:
                raise TradeUpError("POOL_RARITY_MISMATCH", skin.skin_id)
            if skin.skin_id in seen:
                raise TradeUpError("DUPLICATE_OUTPUT", skin.skin_id)
            seen.add(skin.skin_id)
            low, high = _check_range(skin)
            output_float = low + average * (high - low)
            wears = _candidate_wears(output_float, low, high, margin)
            valued = [
                (price * (1 - fee_rate), price, wear)
                for wear in wears
                if (price := sale_prices.get((skin.skin_id, wear))) is not None
            ]
            if len(valued) == len(wears):
                net_value, sale_price, _ = min(valued, key=lambda entry: entry[0])
            else:
                net_value = sale_price = None
            outcomes.append(
                Outcome(
                    skin_id=skin.skin_id,
                    probability=share,
                    output_float=output_float,
                    wear=wear_band(output_float),
                    near_boundary=len(wears) > 1,
                    sale_price=sale_price,
                    net_value=net_value,
                )
            )
    outcomes.sort(key=lambda outcome: outcome.skin_id)

    if sum(outcome.probability for outcome in outcomes) != 1:
        raise TradeUpError("PROBABILITY_SUM_INVALID")

    complete = all(outcome.net_value is not None for outcome in outcomes)
    if not complete:
        return TradeUpResult(tuple(outcomes), total_cost, fee_rate, False, None, None, None, None, None)

    proceeds = sum(
        (outcome.probability * Fraction(outcome.net_value) for outcome in outcomes), Fraction(0)
    )
    profits = [outcome.net_value - total_cost for outcome in outcomes]
    return TradeUpResult(
        outcomes=tuple(outcomes),
        total_cost=total_cost,
        fee_rate=fee_rate,
        complete=True,
        expected_net_proceeds=proceeds,
        expected_profit=proceeds - Fraction(total_cost),
        probability_of_profit=sum(
            (outcome.probability for outcome, profit in zip(outcomes, profits) if profit > 0),
            Fraction(0),
        ),
        worst_case_profit=min(profits),
        best_case_profit=max(profits),
    )
