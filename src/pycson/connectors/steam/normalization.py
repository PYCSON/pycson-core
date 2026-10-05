"""Exact Steam V1 price and volume wire normalization."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Mapping

from .result_types import FieldNormalizationDiagnostic, NormalizationState


_PRICE_PATTERNS = {
    "USD": re.compile(r"^\$([0-9]+\.[0-9]{2})$"),
    "EUR": re.compile(r"^([0-9]+),([0-9]{2})€$"),
    "CNY": re.compile(r"^¥ ([0-9]+\.[0-9]{2})$"),
}
_EUR_WHOLE_PATTERN = re.compile(r"^([0-9]+),--€$")
_VOLUME_PATTERN = re.compile(r"^(0|[1-9][0-9]*)$")
_CURRENCY_MARKERS = {"$": "USD", "€": "EUR", "¥": "CNY"}


@dataclass(frozen=True, slots=True)
class NormalizedQuoteFields:
    lowest_price: Decimal | None
    median_price: Decimal | None
    volume: int | None
    diagnostics: tuple[FieldNormalizationDiagnostic, ...]
    currency_mismatch: bool


def _json_type_name(value: Any) -> str:
    if value is None:
        return "null"
    if type(value) is bool:
        return "boolean"
    if type(value) is str:
        return "string"
    if type(value) is int:
        return "integer"
    if type(value) is float:
        return "number"
    if type(value) is list:
        return "array"
    if type(value) is dict:
        return "object"
    return type(value).__name__


def classify_wire_field(
    payload: Mapping[str, Any], field_name: str
) -> tuple[str | None, FieldNormalizationDiagnostic]:
    if field_name not in payload:
        return None, FieldNormalizationDiagnostic(
            field_name, NormalizationState.ABSENT, code="FIELD_ABSENT"
        )

    value = payload[field_name]
    if type(value) is not str:
        return None, FieldNormalizationDiagnostic(
            field_name,
            NormalizationState.UNPARSEABLE,
            code="WRONG_JSON_TYPE" if value is not None else "NULL_VALUE",
            raw_json_type=_json_type_name(value),
        )
    if value == "":
        return None, FieldNormalizationDiagnostic(
            field_name,
            NormalizationState.UNPARSEABLE,
            code="EMPTY_STRING",
            raw_text=value,
            raw_json_type="string",
        )
    return value, FieldNormalizationDiagnostic(
        field_name,
        NormalizationState.VALID,
        raw_text=value,
        raw_json_type="string",
    )


def _has_currency_contradiction(raw: str, expected_currency: str) -> bool:
    return any(
        marker in raw and currency != expected_currency
        for marker, currency in _CURRENCY_MARKERS.items()
    )


def _parse_price(
    payload: Mapping[str, Any], field_name: str, expected_currency: str
) -> tuple[Decimal | None, FieldNormalizationDiagnostic, bool]:
    raw, diagnostic = classify_wire_field(payload, field_name)
    if raw is None:
        return None, diagnostic, False
    if _has_currency_contradiction(raw, expected_currency):
        return None, FieldNormalizationDiagnostic(
            field_name,
            NormalizationState.UNPARSEABLE,
            code="CURRENCY_MARKER_CONTRADICTION",
            raw_text=raw,
            raw_json_type="string",
        ), True

    if expected_currency == "EUR":
        match = _PRICE_PATTERNS["EUR"].fullmatch(raw)
        if match:
            value = Decimal(f"{match.group(1)}.{match.group(2)}")
        else:
            whole_match = _EUR_WHOLE_PATTERN.fullmatch(raw)
            if not whole_match:
                return None, FieldNormalizationDiagnostic(
                    field_name,
                    NormalizationState.UNPARSEABLE,
                    code="PRICE_GRAMMAR_MISMATCH",
                    raw_text=raw,
                    raw_json_type="string",
                ), False
            value = Decimal(whole_match.group(1))
    else:
        match = _PRICE_PATTERNS[expected_currency].fullmatch(raw)
        if not match:
            return None, FieldNormalizationDiagnostic(
                field_name,
                NormalizationState.UNPARSEABLE,
                code="PRICE_GRAMMAR_MISMATCH",
                raw_text=raw,
                raw_json_type="string",
            ), False
        value = Decimal(match.group(1))

    return value, diagnostic, False


def _parse_volume(
    payload: Mapping[str, Any]
) -> tuple[int | None, FieldNormalizationDiagnostic]:
    raw, diagnostic = classify_wire_field(payload, "volume")
    if raw is None:
        return None, diagnostic
    if not _VOLUME_PATTERN.fullmatch(raw):
        return None, FieldNormalizationDiagnostic(
            "volume",
            NormalizationState.UNPARSEABLE,
            code="VOLUME_GRAMMAR_MISMATCH",
            raw_text=raw,
            raw_json_type="string",
        )
    # Bounded leaves avoid the runtime decimal digit limit. Balanced merges
    # avoid repeatedly multiplying an ever-growing accumulator.
    powers: dict[int, int] = {}

    def convert(start: int, end: int) -> int:
        width = end - start
        if width <= 9:
            return int(raw[start:end], 10)
        middle = start + width // 2
        right_width = end - middle
        if right_width not in powers:
            powers[right_width] = pow(10, right_width)
        return convert(start, middle) * powers[right_width] + convert(middle, end)

    return convert(0, len(raw)), diagnostic


def normalize_quote_fields(
    payload: Mapping[str, Any], expected_currency: str
) -> NormalizedQuoteFields:
    lowest, lowest_diag, lowest_mismatch = _parse_price(
        payload, "lowest_price", expected_currency
    )
    median, median_diag, median_mismatch = _parse_price(
        payload, "median_price", expected_currency
    )
    volume, volume_diag = _parse_volume(payload)
    return NormalizedQuoteFields(
        lowest_price=lowest,
        median_price=median,
        volume=volume,
        diagnostics=(lowest_diag, median_diag, volume_diag),
        currency_mismatch=lowest_mismatch or median_mismatch,
    )
