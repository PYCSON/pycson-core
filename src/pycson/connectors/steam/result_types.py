"""Immutable connector-specific result and diagnostic types."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import TypeAlias

from pycson.contracts import QuoteObservation


class NormalizationState(str, Enum):
    ABSENT = "ABSENT"
    VALID = "VALID"
    UNPARSEABLE = "UNPARSEABLE"


class FailureStage(str, Enum):
    PRE_REQUEST_FAILURE = "PRE_REQUEST_FAILURE"
    TRANSPORT_HTTP_FAILURE = "TRANSPORT_HTTP_FAILURE"
    RESPONSE_NORMALIZATION_FAILURE = "RESPONSE_NORMALIZATION_FAILURE"


class FailureCode(str, Enum):
    INVALID_REQUEST_INPUT = "INVALID_REQUEST_INPUT"
    UNSUPPORTED_APP_ID = "UNSUPPORTED_APP_ID"
    UNSUPPORTED_CURRENCY_ID = "UNSUPPORTED_CURRENCY_ID"
    INVALID_TIMEOUT = "INVALID_TIMEOUT"
    UNREPRESENTABLE_ITEM_IDENTITY = "UNREPRESENTABLE_ITEM_IDENTITY"
    TRANSPORT_ERROR = "TRANSPORT_ERROR"
    HTTP_429 = "HTTP_429"
    HTTP_4XX = "HTTP_4XX"
    HTTP_5XX = "HTTP_5XX"
    HTTP_OTHER_NON_2XX = "HTTP_OTHER_NON_2XX"
    UNSUPPORTED_CONTENT_ENCODING = "UNSUPPORTED_CONTENT_ENCODING"
    DECODE_ERROR = "DECODE_ERROR"
    UNSUPPORTED_CONTENT_TYPE = "UNSUPPORTED_CONTENT_TYPE"
    JSON_PARSE_ERROR = "JSON_PARSE_ERROR"
    SHAPE_ERROR = "SHAPE_ERROR"
    SEMANTIC_FAILURE = "SEMANTIC_FAILURE"
    SEMANTIC_NO_QUOTE = "SEMANTIC_NO_QUOTE"
    CURRENCY_RESPONSE_MISMATCH = "CURRENCY_RESPONSE_MISMATCH"
    PRICE_PARSE_ERROR = "PRICE_PARSE_ERROR"


@dataclass(frozen=True, slots=True)
class FieldNormalizationDiagnostic:
    field_name: str
    state: NormalizationState
    code: str | None = None
    raw_text: str | None = None
    raw_json_type: str | None = None


@dataclass(frozen=True, slots=True)
class FailureResult:
    stage: FailureStage
    code: FailureCode
    endpoint_id: str
    request_identity_hash: str | None
    attempt_count: int
    http_status: int | None
    response_received_at: datetime | None
    occurred_at: datetime
    safe_message: str | None = None
    normalization_diagnostics: tuple[FieldNormalizationDiagnostic, ...] | None = None


@dataclass(frozen=True, slots=True)
class SteamQuoteSuccess:
    observation: QuoteObservation
    normalization_diagnostics: tuple[FieldNormalizationDiagnostic, ...]
    endpoint_id: str
    request_identity_hash: str
    attempt_count: int
    response_received_at: datetime


SteamQuoteFetchResult: TypeAlias = SteamQuoteSuccess | FailureResult


@dataclass(frozen=True, slots=True)
class CompletedHttpResponse:
    status: int
    headers: tuple[tuple[str, str], ...]
    body: bytes

    def header(self, name: str) -> str | None:
        target = name.casefold()
        for key, value in self.headers:
            if key.casefold() == target:
                return value
        return None


class TransportFailure(Exception):
    """Safe transport failure with an optional already-observed HTTP status."""

    def __init__(self, safe_message: str, http_status: int | None = None) -> None:
        super().__init__(safe_message)
        self.safe_message = safe_message
        self.http_status = http_status
