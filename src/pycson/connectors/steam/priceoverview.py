"""Bounded anonymous Steam priceoverview request and normalization pipeline."""

from __future__ import annotations

import gzip
import http.client
import json
import math
import ssl
import zlib
from dataclasses import dataclass
from datetime import datetime, timezone
from email.message import Message
from typing import Any, Callable, Mapping, Protocol
from urllib.parse import urlencode
from uuid import uuid4

from pycson.contracts import (
    AuthMode,
    ItemIdentity,
    Observation,
    Provenance,
    QuoteObservation,
    compute_request_identity_hash,
)

from .normalization import normalize_quote_fields
from .result_types import (
    CompletedHttpResponse,
    FailureCode,
    FailureResult,
    FailureStage,
    SteamQuoteFetchResult,
    SteamQuoteSuccess,
    TransportFailure,
)


ENDPOINT_ID = "steam.market.priceoverview"
STEAM_HOST = "steamcommunity.com"
STEAM_PATH = "/market/priceoverview/"
CONNECTOR_VERSION = "1"
PARSER_VERSION = "1"
NORMALIZER_VERSION = "1"
SUPPORTED_APP_ID = "730"
CURRENCY_BY_ID = {"1": "USD", "3": "EUR", "23": "CNY"}
DEFAULT_TIMEOUT_SECONDS = 10.0


@dataclass(frozen=True, slots=True)
class SteamPriceOverviewRequest:
    appid: str
    currency_id: str
    market_hash_name: str
    canonical_item_key: str


class SteamTransport(Protocol):
    def request(
        self, request: SteamPriceOverviewRequest, timeout_seconds: float
    ) -> CompletedHttpResponse: ...


class StandardLibrarySteamTransport:
    """One-attempt verified-TLS transport; it does not follow redirects."""

    def request(
        self, request: SteamPriceOverviewRequest, timeout_seconds: float
    ) -> CompletedHttpResponse:
        context = ssl.create_default_context()
        connection = http.client.HTTPSConnection(
            STEAM_HOST, timeout=timeout_seconds, context=context
        )
        path = f"{STEAM_PATH}?{urlencode({
            'appid': request.appid,
            'currency': request.currency_id,
            'market_hash_name': request.market_hash_name,
        })}"
        status: int | None = None
        try:
            connection.request(
                "GET",
                path,
                headers={
                    "Accept": "application/json",
                    "Accept-Encoding": "gzip",
                },
            )
            response = connection.getresponse()
            status = response.status
            headers = tuple(response.getheaders())
            body = response.read()
            return CompletedHttpResponse(status, headers, body)
        except Exception as exc:
            raise TransportFailure(
                "Steam HTTP request or complete body read failed.", status
            ) from exc
        finally:
            connection.close()


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _new_id() -> str:
    return str(uuid4())


def _failure(
    *,
    clock: Callable[[], datetime],
    code: FailureCode,
    stage: FailureStage,
    request_identity_hash: str | None,
    attempt_count: int,
    http_status: int | None = None,
    response_received_at: datetime | None = None,
    safe_message: str | None = None,
    normalization_diagnostics=None,
) -> FailureResult:
    return FailureResult(
        stage=stage,
        code=code,
        endpoint_id=ENDPOINT_ID,
        request_identity_hash=request_identity_hash,
        attempt_count=attempt_count,
        http_status=http_status,
        response_received_at=response_received_at,
        occurred_at=clock(),
        safe_message=safe_message,
        normalization_diagnostics=normalization_diagnostics,
    )


def _structurally_valid(request: object) -> bool:
    if type(request) is not SteamPriceOverviewRequest:
        return False
    return type(request.canonical_item_key) is str and all(
        type(value) is str and value != ""
        for value in (
            request.appid,
            request.currency_id,
            request.market_hash_name,
        )
    )


def _identity_hash(request: SteamPriceOverviewRequest) -> str:
    return compute_request_identity_hash(
        {
            "endpoint_id": ENDPOINT_ID,
            "appid": request.appid,
            "currency_id": request.currency_id,
            "market_hash_name": request.market_hash_name,
        }
    )


def _http_failure_code(status: int) -> FailureCode:
    if status == 429:
        return FailureCode.HTTP_429
    if 400 <= status <= 499:
        return FailureCode.HTTP_4XX
    if 500 <= status <= 599:
        return FailureCode.HTTP_5XX
    return FailureCode.HTTP_OTHER_NON_2XX


def _decode_body(response: CompletedHttpResponse) -> bytes:
    encoding = response.header("Content-Encoding")
    if encoding is None or encoding.casefold() == "identity":
        return response.body
    if encoding.casefold() == "gzip":
        try:
            return gzip.decompress(response.body)
        except (OSError, EOFError, zlib.error) as exc:
            raise ValueError(FailureCode.DECODE_ERROR) from exc
    raise ValueError(FailureCode.UNSUPPORTED_CONTENT_ENCODING)


def _content_type_supported(raw: str | None) -> bool:
    if raw is None:
        return False
    message = Message()
    message["content-type"] = raw
    if message.get_content_type().casefold() != "application/json":
        return False
    charset = message.get_param("charset", header="content-type")
    return charset is None or charset.casefold() in {"utf-8", "utf8"}


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _reject_nonfinite(value: str) -> None:
    raise ValueError(f"non-finite JSON constant: {value}")


def _parse_json(raw: str) -> Any:
    return json.loads(
        raw,
        object_pairs_hook=_reject_duplicate_keys,
        parse_constant=_reject_nonfinite,
    )


def execute_priceoverview(
    request: SteamPriceOverviewRequest,
    *,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    transport: SteamTransport | None = None,
    clock: Callable[[], datetime] = _utc_now,
    id_factory: Callable[[], str] = _new_id,
) -> SteamQuoteFetchResult:
    if not _structurally_valid(request):
        return _failure(
            clock=clock,
            code=FailureCode.INVALID_REQUEST_INPUT,
            stage=FailureStage.PRE_REQUEST_FAILURE,
            request_identity_hash=None,
            attempt_count=0,
        )

    request_hash = _identity_hash(request)
    if request.appid != SUPPORTED_APP_ID:
        return _failure(
            clock=clock,
            code=FailureCode.UNSUPPORTED_APP_ID,
            stage=FailureStage.PRE_REQUEST_FAILURE,
            request_identity_hash=request_hash,
            attempt_count=0,
        )
    if request.currency_id not in CURRENCY_BY_ID:
        return _failure(
            clock=clock,
            code=FailureCode.UNSUPPORTED_CURRENCY_ID,
            stage=FailureStage.PRE_REQUEST_FAILURE,
            request_identity_hash=request_hash,
            attempt_count=0,
        )
    try:
        valid_timeout = (
            type(timeout_seconds) in {int, float}
            and math.isfinite(timeout_seconds)
            and timeout_seconds > 0
        )
    except OverflowError:
        valid_timeout = False
    if not valid_timeout:
        return _failure(
            clock=clock,
            code=FailureCode.INVALID_TIMEOUT,
            stage=FailureStage.PRE_REQUEST_FAILURE,
            request_identity_hash=request_hash,
            attempt_count=0,
        )

    try:
        identity = ItemIdentity(
            canonical_item_key=request.canonical_item_key,
            source_item_name=request.market_hash_name,
            source_item_id=None,
        )
    except ValueError:
        return _failure(
            clock=clock,
            code=FailureCode.UNREPRESENTABLE_ITEM_IDENTITY,
            stage=FailureStage.PRE_REQUEST_FAILURE,
            request_identity_hash=request_hash,
            attempt_count=0,
        )

    active_transport = transport or StandardLibrarySteamTransport()
    try:
        response = active_transport.request(request, float(timeout_seconds))
    except TransportFailure as exc:
        code = (
            _http_failure_code(exc.http_status)
            if exc.http_status is not None and not 200 <= exc.http_status <= 299
            else FailureCode.TRANSPORT_ERROR
        )
        return _failure(
            clock=clock,
            code=code,
            stage=FailureStage.TRANSPORT_HTTP_FAILURE,
            request_identity_hash=request_hash,
            attempt_count=1,
            http_status=exc.http_status,
            safe_message=exc.safe_message,
        )
    except Exception:
        return _failure(
            clock=clock,
            code=FailureCode.TRANSPORT_ERROR,
            stage=FailureStage.TRANSPORT_HTTP_FAILURE,
            request_identity_hash=request_hash,
            attempt_count=1,
            safe_message="Steam transport failed.",
        )

    response_received_at = clock()
    if not 200 <= response.status <= 299:
        return _failure(
            clock=clock,
            code=_http_failure_code(response.status),
            stage=FailureStage.TRANSPORT_HTTP_FAILURE,
            request_identity_hash=request_hash,
            attempt_count=1,
            http_status=response.status,
            response_received_at=response_received_at,
        )

    try:
        decoded_body = _decode_body(response)
    except ValueError as exc:
        return _failure(
            clock=clock,
            code=exc.args[0],
            stage=FailureStage.RESPONSE_NORMALIZATION_FAILURE,
            request_identity_hash=request_hash,
            attempt_count=1,
            http_status=response.status,
            response_received_at=response_received_at,
        )
    if not _content_type_supported(response.header("Content-Type")):
        return _failure(
            clock=clock,
            code=FailureCode.UNSUPPORTED_CONTENT_TYPE,
            stage=FailureStage.RESPONSE_NORMALIZATION_FAILURE,
            request_identity_hash=request_hash,
            attempt_count=1,
            http_status=response.status,
            response_received_at=response_received_at,
        )
    try:
        text = decoded_body.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        return _failure(
            clock=clock,
            code=FailureCode.DECODE_ERROR,
            stage=FailureStage.RESPONSE_NORMALIZATION_FAILURE,
            request_identity_hash=request_hash,
            attempt_count=1,
            http_status=response.status,
            response_received_at=response_received_at,
        )
    try:
        payload = _parse_json(text)
    except (json.JSONDecodeError, ValueError):
        return _failure(
            clock=clock,
            code=FailureCode.JSON_PARSE_ERROR,
            stage=FailureStage.RESPONSE_NORMALIZATION_FAILURE,
            request_identity_hash=request_hash,
            attempt_count=1,
            http_status=response.status,
            response_received_at=response_received_at,
        )
    if type(payload) is not dict or "success" not in payload or type(payload["success"]) is not bool:
        return _failure(
            clock=clock,
            code=FailureCode.SHAPE_ERROR,
            stage=FailureStage.RESPONSE_NORMALIZATION_FAILURE,
            request_identity_hash=request_hash,
            attempt_count=1,
            http_status=response.status,
            response_received_at=response_received_at,
        )
    if payload["success"] is False:
        # Fail-closed design rule, not a characterized live Steam response.
        return _failure(
            clock=clock,
            code=FailureCode.SEMANTIC_FAILURE,
            stage=FailureStage.RESPONSE_NORMALIZATION_FAILURE,
            request_identity_hash=request_hash,
            attempt_count=1,
            http_status=response.status,
            response_received_at=response_received_at,
        )

    currency = CURRENCY_BY_ID[request.currency_id]
    normalized = normalize_quote_fields(payload, currency)
    if normalized.currency_mismatch:
        return _failure(
            clock=clock,
            code=FailureCode.CURRENCY_RESPONSE_MISMATCH,
            stage=FailureStage.RESPONSE_NORMALIZATION_FAILURE,
            request_identity_hash=request_hash,
            attempt_count=1,
            http_status=response.status,
            response_received_at=response_received_at,
            normalization_diagnostics=normalized.diagnostics,
        )
    if normalized.lowest_price is None and normalized.median_price is None:
        any_price_unparseable = any(
            diagnostic.code not in {None, "FIELD_ABSENT"}
            for diagnostic in normalized.diagnostics[:2]
        )
        return _failure(
            clock=clock,
            code=(
                FailureCode.PRICE_PARSE_ERROR
                if any_price_unparseable
                else FailureCode.SEMANTIC_NO_QUOTE
            ),
            stage=FailureStage.RESPONSE_NORMALIZATION_FAILURE,
            request_identity_hash=request_hash,
            attempt_count=1,
            http_status=response.status,
            response_received_at=response_received_at,
            normalization_diagnostics=normalized.diagnostics,
        )

    provenance = Provenance(
        connector_name="steam",
        connector_version=CONNECTOR_VERSION,
        endpoint_id=ENDPOINT_ID,
        parser_version=PARSER_VERSION,
        normalizer_version=NORMALIZER_VERSION,
        auth_mode=AuthMode.ANONYMOUS,
        request_identity_hash=request_hash,
        raw_payload_ref=None,
    )
    observation = QuoteObservation(
        observation=Observation(
            observation_id=id_factory(),
            source="steam",
            observed_at=response_received_at,
            provenance=provenance,
        ),
        identity=identity,
        currency=currency,
        lowest_listing_price=normalized.lowest_price,
        median_price=normalized.median_price,
        reported_volume=normalized.volume,
    )
    return SteamQuoteSuccess(
        observation=observation,
        normalization_diagnostics=normalized.diagnostics,
        endpoint_id=ENDPOINT_ID,
        request_identity_hash=request_hash,
        attempt_count=1,
        response_received_at=response_received_at,
    )
