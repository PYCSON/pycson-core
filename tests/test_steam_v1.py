from __future__ import annotations

import gzip
import json
import math
import unittest
from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from pycson.connectors.steam.normalization import classify_wire_field
from pycson.connectors.steam.priceoverview import (
    CURRENCY_BY_ID,
    ENDPOINT_ID,
    StandardLibrarySteamTransport,
    SteamPriceOverviewRequest,
    execute_priceoverview,
)
from pycson.connectors.steam.result_types import (
    CompletedHttpResponse,
    FailureCode,
    FailureResult,
    FailureStage,
    NormalizationState,
    SteamQuoteSuccess,
    TransportFailure,
)
from pycson.contracts import AuthMode, compute_request_identity_hash


NOW = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)


def request(**overrides):
    values = {
        "appid": "730",
        "currency_id": "1",
        "market_hash_name": "AK-47 | Redline (Field-Tested)",
        "canonical_item_key": "canonical-ak-redline-ft",
    }
    values.update(overrides)
    return SteamPriceOverviewRequest(**values)


def response(payload=None, *, status=200, headers=None, body=None):
    if body is None:
        body = json.dumps(
            payload
            if payload is not None
            else {
                "success": True,
                "lowest_price": "$1.25",
                "median_price": "$1.30",
                "volume": "82",
            },
            ensure_ascii=False,
        ).encode("utf-8")
    return CompletedHttpResponse(
        status=status,
        headers=tuple((("Content-Type", "application/json"),) if headers is None else headers),
        body=body,
    )


class FakeTransport:
    def __init__(self, outcome):
        self.outcome = outcome
        self.calls = []

    def request(self, req, timeout_seconds):
        self.calls.append((req, timeout_seconds))
        if isinstance(self.outcome, BaseException):
            raise self.outcome
        return self.outcome


def execute(outcome=None, req=None, **kwargs):
    transport = FakeTransport(outcome or response())
    result = execute_priceoverview(
        req or request(),
        transport=transport,
        clock=kwargs.pop("clock", lambda: NOW),
        id_factory=kwargs.pop("id_factory", lambda: "observation-1"),
        **kwargs,
    )
    return result, transport


class RequestPolicyTests(unittest.TestCase):
    def test_all_request_fields_are_required(self):
        with self.assertRaises(TypeError):
            SteamPriceOverviewRequest()  # type: ignore[call-arg]

    def test_empty_market_hash_name_is_structurally_rejected(self):
        result, transport = execute(req=request(market_hash_name=""))
        self.assertEqual(result.code, FailureCode.INVALID_REQUEST_INPUT)
        self.assertEqual(result.stage, FailureStage.PRE_REQUEST_FAILURE)
        self.assertIsNone(result.request_identity_hash)
        self.assertEqual(result.attempt_count, 0)
        self.assertEqual(transport.calls, [])

    def test_empty_currency_id_is_structurally_rejected(self):
        result, transport = execute(req=request(currency_id=""))
        self.assertEqual(result.code, FailureCode.INVALID_REQUEST_INPUT)
        self.assertEqual(result.stage, FailureStage.PRE_REQUEST_FAILURE)
        self.assertIsNone(result.request_identity_hash)
        self.assertEqual(result.attempt_count, 0)
        self.assertEqual(transport.calls, [])

    def test_appid_is_independently_required(self):
        with self.assertRaises(TypeError):
            SteamPriceOverviewRequest(
                currency_id="1", market_hash_name="raw name", canonical_item_key="key"
            )

    def test_currency_id_is_independently_required(self):
        with self.assertRaises(TypeError):
            SteamPriceOverviewRequest(
                appid="730", market_hash_name="raw name", canonical_item_key="key"
            )

    def test_appid_is_not_trimmed_or_normalized(self):
        req = request(appid=" 730 ")
        result, transport = execute(req=req)
        expected = compute_request_identity_hash(
            {
                "endpoint_id": "steam.market.priceoverview",
                "appid": req.appid,
                "currency_id": req.currency_id,
                "market_hash_name": req.market_hash_name,
            }
        )
        self.assertEqual(req.appid, " 730 ")
        self.assertEqual(result.code, FailureCode.UNSUPPORTED_APP_ID)
        self.assertEqual(result.stage, FailureStage.PRE_REQUEST_FAILURE)
        self.assertEqual(result.request_identity_hash, expected)
        self.assertEqual(result.attempt_count, 0)
        self.assertEqual(transport.calls, [])

    def test_currency_id_is_not_trimmed_or_normalized(self):
        req = request(currency_id=" 1 ")
        result, transport = execute(req=req)
        expected = compute_request_identity_hash(
            {
                "endpoint_id": "steam.market.priceoverview",
                "appid": req.appid,
                "currency_id": req.currency_id,
                "market_hash_name": req.market_hash_name,
            }
        )
        self.assertEqual(req.currency_id, " 1 ")
        self.assertEqual(result.code, FailureCode.UNSUPPORTED_CURRENCY_ID)
        self.assertEqual(result.stage, FailureStage.PRE_REQUEST_FAILURE)
        self.assertEqual(result.request_identity_hash, expected)
        self.assertEqual(result.attempt_count, 0)
        self.assertEqual(transport.calls, [])

    def test_empty_canonical_item_key_is_unrepresentable_with_preserved_hash(self):
        req = request(canonical_item_key="")
        result, transport = execute(req=req)
        expected = compute_request_identity_hash(
            {
                "endpoint_id": "steam.market.priceoverview",
                "appid": req.appid,
                "currency_id": req.currency_id,
                "market_hash_name": req.market_hash_name,
            }
        )
        self.assertEqual(req.canonical_item_key, "")
        self.assertEqual(result.code, FailureCode.UNREPRESENTABLE_ITEM_IDENTITY)
        self.assertEqual(result.stage, FailureStage.PRE_REQUEST_FAILURE)
        self.assertEqual(result.request_identity_hash, expected)
        self.assertEqual(result.attempt_count, 0)
        self.assertEqual(transport.calls, [])

    def test_huge_integer_timeout_is_invalid_with_preserved_hash(self):
        req = request()
        result, transport = execute(req=req, timeout_seconds=10**400)
        expected = compute_request_identity_hash(
            {
                "endpoint_id": "steam.market.priceoverview",
                "appid": req.appid,
                "currency_id": req.currency_id,
                "market_hash_name": req.market_hash_name,
            }
        )
        self.assertEqual(result.code, FailureCode.INVALID_TIMEOUT)
        self.assertEqual(result.stage, FailureStage.PRE_REQUEST_FAILURE)
        self.assertEqual(result.request_identity_hash, expected)
        self.assertEqual(result.attempt_count, 0)
        self.assertEqual(transport.calls, [])

    def test_structural_validation_precedes_hash_and_policy(self):
        result, transport = execute(req=request(appid=""))
        self.assertEqual(result.code, FailureCode.INVALID_REQUEST_INPUT)
        self.assertIsNone(result.request_identity_hash)
        self.assertEqual(result.attempt_count, 0)
        self.assertEqual(transport.calls, [])

    def test_structural_validation_rejects_non_strings_without_trimming(self):
        bad = SteamPriceOverviewRequest("730", "1", 7, "key")  # type: ignore[arg-type]
        result, _ = execute(req=bad)
        self.assertEqual(result.code, FailureCode.INVALID_REQUEST_INPUT)

    def test_whitespace_only_market_hash_name_is_unrepresentable(self):
        result, transport = execute(req=request(market_hash_name=" "))
        self.assertEqual(result.stage, FailureStage.PRE_REQUEST_FAILURE)
        self.assertEqual(result.code, FailureCode.UNREPRESENTABLE_ITEM_IDENTITY)
        self.assertEqual(result.attempt_count, 0)
        self.assertEqual(transport.calls, [])

    def test_whitespace_only_canonical_item_key_is_unrepresentable(self):
        result, transport = execute(req=request(canonical_item_key="\t"))
        self.assertEqual(result.stage, FailureStage.PRE_REQUEST_FAILURE)
        self.assertEqual(result.code, FailureCode.UNREPRESENTABLE_ITEM_IDENTITY)
        self.assertEqual(result.attempt_count, 0)
        self.assertEqual(transport.calls, [])

    def test_both_identity_values_whitespace_only_return_one_failure(self):
        result, transport = execute(
            req=request(canonical_item_key=" ", market_hash_name="\n")
        )
        self.assertIsInstance(result, FailureResult)
        self.assertEqual(result.code, FailureCode.UNREPRESENTABLE_ITEM_IDENTITY)
        self.assertEqual(result.attempt_count, 0)
        self.assertEqual(transport.calls, [])

    def test_unsupported_app_precedes_unrepresentable_identity(self):
        result, transport = execute(
            req=request(appid="570", canonical_item_key=" ", market_hash_name=" ")
        )
        self.assertEqual(result.code, FailureCode.UNSUPPORTED_APP_ID)
        self.assertEqual(result.attempt_count, 0)
        self.assertEqual(transport.calls, [])

    def test_unsupported_currency_precedes_unrepresentable_identity(self):
        result, transport = execute(
            req=request(currency_id="999", canonical_item_key=" ", market_hash_name=" ")
        )
        self.assertEqual(result.code, FailureCode.UNSUPPORTED_CURRENCY_ID)
        self.assertEqual(result.attempt_count, 0)
        self.assertEqual(transport.calls, [])

    def test_invalid_timeout_precedes_unrepresentable_identity(self):
        result, transport = execute(
            req=request(canonical_item_key=" ", market_hash_name=" "),
            timeout_seconds=0,
        )
        self.assertEqual(result.code, FailureCode.INVALID_TIMEOUT)
        self.assertEqual(result.attempt_count, 0)
        self.assertEqual(transport.calls, [])

    def test_unrepresentable_identity_preserves_independently_computed_hash(self):
        req = request(market_hash_name=" ")
        result, transport = execute(req=req)
        expected = compute_request_identity_hash(
            {
                "endpoint_id": "steam.market.priceoverview",
                "appid": req.appid,
                "currency_id": req.currency_id,
                "market_hash_name": req.market_hash_name,
            }
        )
        self.assertEqual(result.code, FailureCode.UNREPRESENTABLE_ITEM_IDENTITY)
        self.assertEqual(result.request_identity_hash, expected)
        self.assertEqual(result.attempt_count, 0)
        self.assertEqual(transport.calls, [])

    def test_identity_hash_exact_descriptor_and_ordering(self):
        req = request()
        result, _ = execute(req=req)
        expected = compute_request_identity_hash(
            {
                "endpoint_id": ENDPOINT_ID,
                "appid": req.appid,
                "currency_id": req.currency_id,
                "market_hash_name": req.market_hash_name,
            }
        )
        self.assertEqual(result.request_identity_hash, expected)

    def test_unsupported_app_is_hashable_pre_request_failure(self):
        result, transport = execute(req=request(appid="570"))
        self.assertEqual(result.code, FailureCode.UNSUPPORTED_APP_ID)
        self.assertIsNotNone(result.request_identity_hash)
        self.assertEqual(result.attempt_count, 0)
        self.assertFalse(transport.calls)

    def test_unsupported_currency_is_hashable_pre_request_failure(self):
        result, transport = execute(req=request(currency_id="999"))
        self.assertEqual(result.code, FailureCode.UNSUPPORTED_CURRENCY_ID)
        self.assertIsNotNone(result.request_identity_hash)
        self.assertFalse(transport.calls)

    def test_supported_currency_ids_map_exactly(self):
        self.assertEqual(CURRENCY_BY_ID, {"1": "USD", "3": "EUR", "23": "CNY"})

    def test_timeout_must_be_positive_finite_and_excluded_from_hash(self):
        hashes = set()
        for value in (0, -1, math.nan, math.inf, "10"):
            with self.subTest(value=value):
                result, transport = execute(timeout_seconds=value)  # type: ignore[arg-type]
                self.assertEqual(result.code, FailureCode.INVALID_TIMEOUT)
                self.assertFalse(transport.calls)
                hashes.add(result.request_identity_hash)
        ok_a, _ = execute(timeout_seconds=1)
        ok_b, _ = execute(timeout_seconds=20)
        self.assertEqual(ok_a.request_identity_hash, ok_b.request_identity_hash)
        self.assertEqual(hashes, {ok_a.request_identity_hash})

    def test_one_attempt_no_retry(self):
        result, transport = execute(TransportFailure("safe"))
        self.assertEqual(result.code, FailureCode.TRANSPORT_ERROR)
        self.assertEqual(result.attempt_count, 1)
        self.assertEqual(len(transport.calls), 1)


class StandardLibraryTransportTests(unittest.TestCase):
    @patch("pycson.connectors.steam.priceoverview.http.client.HTTPSConnection")
    @patch("pycson.connectors.steam.priceoverview.ssl.create_default_context")
    def test_verified_tls_get_query_and_anonymous_headers(self, context_factory, connection_type):
        context = object()
        context_factory.return_value = context
        http_response = Mock()
        http_response.status = 302
        http_response.getheaders.return_value = [("Location", "https://example.invalid")]
        http_response.read.return_value = b"redirect"
        connection = connection_type.return_value
        connection.getresponse.return_value = http_response

        result = StandardLibrarySteamTransport().request(request(), 7.5)

        connection_type.assert_called_once_with(
            "steamcommunity.com", timeout=7.5, context=context
        )
        method, target = connection.request.call_args.args[:2]
        headers = connection.request.call_args.kwargs["headers"]
        self.assertEqual(method, "GET")
        self.assertEqual(urlsplit(target).path, "/market/priceoverview/")
        self.assertEqual(
            parse_qs(urlsplit(target).query),
            {
                "appid": ["730"],
                "currency": ["1"],
                "market_hash_name": [request().market_hash_name],
            },
        )
        self.assertEqual(headers["Accept"], "application/json")
        self.assertEqual(headers["Accept-Encoding"], "gzip")
        self.assertNotIn("Cookie", headers)
        self.assertNotIn("Authorization", headers)
        self.assertEqual(result.status, 302)
        self.assertEqual(connection.getresponse.call_count, 1)
        connection.close.assert_called_once()

    @patch("pycson.connectors.steam.priceoverview.http.client.HTTPSConnection")
    @patch("pycson.connectors.steam.priceoverview.ssl.create_default_context")
    def test_body_read_failure_preserves_known_status(self, context_factory, connection_type):
        http_response = Mock(status=429)
        http_response.status = 429
        http_response.getheaders.return_value = []
        http_response.read.side_effect = OSError("private low-level detail")
        connection_type.return_value.getresponse.return_value = http_response
        with self.assertRaises(TransportFailure) as caught:
            StandardLibrarySteamTransport().request(request(), 10)
        self.assertEqual(caught.exception.http_status, 429)
        self.assertNotIn("private", caught.exception.safe_message)


class HttpAndEnvelopeTests(unittest.TestCase):
    def test_response_timestamp_is_after_complete_transport_and_observed_at_matches(self):
        values = iter((NOW, NOW + timedelta(seconds=1)))
        result, _ = execute(clock=lambda: next(values))
        self.assertEqual(result.response_received_at, NOW)
        self.assertEqual(result.observation.observation.observed_at, NOW)

    def test_transport_failure_has_no_response_timestamp_and_separate_occurred_at(self):
        result, _ = execute(TransportFailure("safe"), clock=lambda: NOW)
        self.assertIsNone(result.response_received_at)
        self.assertEqual(result.occurred_at, NOW)

    def test_known_non_2xx_body_failure_preserves_status_classification(self):
        result, _ = execute(TransportFailure("incomplete", http_status=429))
        self.assertEqual(result.code, FailureCode.HTTP_429)
        self.assertEqual(result.http_status, 429)
        self.assertIsNone(result.response_received_at)

    def test_http_200_body_failure_is_transport_error(self):
        result, _ = execute(TransportFailure("incomplete", http_status=200))
        self.assertEqual(result.code, FailureCode.TRANSPORT_ERROR)
        self.assertEqual(result.http_status, 200)

    def test_non_2xx_classes_include_429_arbitrary_body(self):
        cases = ((429, FailureCode.HTTP_429), (404, FailureCode.HTTP_4XX), (503, FailureCode.HTTP_5XX), (302, FailureCode.HTTP_OTHER_NON_2XX))
        for status, code in cases:
            with self.subTest(status=status):
                result, _ = execute(response(status=status, body=b"arbitrary"))
                self.assertEqual(result.code, code)
                self.assertEqual(result.http_status, status)

    def test_content_encoding_absent_identity_and_gzip(self):
        body = response().body
        cases = (
            (("Content-Type", "application/json"), body),
            ((("Content-Type", "application/json"), ("Content-Encoding", "IDENTITY")), body),
            ((("Content-Type", "application/json"), ("Content-Encoding", "GZip")), gzip.compress(body)),
        )
        for headers, encoded in cases:
            if headers and isinstance(headers[0], str):
                headers = (headers,)
            with self.subTest(headers=headers):
                result, _ = execute(response(headers=headers, body=encoded))
                self.assertIsInstance(result, SteamQuoteSuccess)

    def test_unsupported_and_corrupt_content_encoding(self):
        unsupported, _ = execute(response(headers=(("Content-Type", "application/json"), ("Content-Encoding", "br"))))
        corrupt, _ = execute(response(headers=(("Content-Type", "application/json"), ("Content-Encoding", "gzip")), body=b"not gzip"))
        self.assertEqual(unsupported.code, FailureCode.UNSUPPORTED_CONTENT_ENCODING)
        self.assertEqual(corrupt.code, FailureCode.DECODE_ERROR)

    def test_corrupt_gzip_deflate_is_decode_error(self):
        body = bytes.fromhex("1f8b0800000000000000") + b"\x07" + b"\0" * 8
        result, _ = execute(
            response(
                headers=(("Content-Type", "application/json"), ("Content-Encoding", "gzip")),
                body=body,
            )
        )
        self.assertIsInstance(result, FailureResult)
        self.assertEqual(result.code, FailureCode.DECODE_ERROR)
        self.assertEqual(result.stage, FailureStage.RESPONSE_NORMALIZATION_FAILURE)

    def test_strict_utf8(self):
        result, _ = execute(response(body=b"\xff"))
        self.assertEqual(result.code, FailureCode.DECODE_ERROR)

    def test_content_type_policy(self):
        accepted, _ = execute(response(headers=(("Content-Type", "Application/Json; Charset=UTF-8"),)))
        for headers in ((), (("Content-Type", "text/html"),), (("Content-Type", "application/json; charset=latin-1"),)):
            with self.subTest(headers=headers):
                rejected, _ = execute(response(headers=headers))
                self.assertEqual(rejected.code, FailureCode.UNSUPPORTED_CONTENT_TYPE)
        self.assertIsInstance(accepted, SteamQuoteSuccess)

    def test_strict_json_rejects_duplicate_nonfinite_and_malformed(self):
        bodies = (
            b'{"success":true,"success":true,"lowest_price":"$1.00"}',
            b'{"success":true,"x":NaN,"lowest_price":"$1.00"}',
            b'{broken',
        )
        for body in bodies:
            with self.subTest(body=body):
                result, _ = execute(response(body=body))
                self.assertEqual(result.code, FailureCode.JSON_PARSE_ERROR)

    def test_strict_json_rejects_infinity_and_negative_infinity(self):
        for constant in (b"Infinity", b"-Infinity"):
            with self.subTest(constant=constant):
                body = b'{"success":true,"x":' + constant + b',"lowest_price":"$1.00"}'
                result, _ = execute(response(body=body))
                self.assertEqual(result.code, FailureCode.JSON_PARSE_ERROR)

    def test_shape_requires_dict_and_actual_bool_success(self):
        bodies = (b"[]", b"{}", b'{"success":1}', b'{"success":"true"}')
        for body in bodies:
            with self.subTest(body=body):
                result, _ = execute(response(body=body))
                self.assertEqual(result.code, FailureCode.SHAPE_ERROR)

    def test_success_false_is_fail_closed_watchpoint(self):
        # Fail-closed design rule, not a characterized live Steam response.
        result, _ = execute(response({"success": False}))
        self.assertEqual(result.code, FailureCode.SEMANTIC_FAILURE)
        self.assertIsNone(result.normalization_diagnostics)


class NormalizationTests(unittest.TestCase):
    def test_shared_field_classification_distinguishes_absent_empty_null_and_types(self):
        cases = (
            ({}, NormalizationState.ABSENT, "FIELD_ABSENT", None),
            ({"x": ""}, NormalizationState.UNPARSEABLE, "EMPTY_STRING", "string"),
            ({"x": None}, NormalizationState.UNPARSEABLE, "NULL_VALUE", "null"),
            ({"x": 82}, NormalizationState.UNPARSEABLE, "WRONG_JSON_TYPE", "integer"),
            ({"x": True}, NormalizationState.UNPARSEABLE, "WRONG_JSON_TYPE", "boolean"),
            ({"x": {}}, NormalizationState.UNPARSEABLE, "WRONG_JSON_TYPE", "object"),
            ({"x": []}, NormalizationState.UNPARSEABLE, "WRONG_JSON_TYPE", "array"),
        )
        for payload, state, code, raw_type in cases:
            with self.subTest(payload=payload):
                raw, diagnostic = classify_wire_field(payload, "x")
                self.assertIsNone(raw)
                self.assertEqual((diagnostic.state, diagnostic.code, diagnostic.raw_json_type), (state, code, raw_type))

    def test_exact_usd_eur_cny_grammars_and_decimal_only(self):
        cases = (
            ("1", "$123.45", Decimal("123.45")),
            ("3", "123,45€", Decimal("123.45")),
            ("3", "123,--€", Decimal("123")),
            ("23", "¥ 123.45", Decimal("123.45")),
        )
        for currency_id, raw, expected in cases:
            with self.subTest(raw=raw):
                result, _ = execute(response({"success": True, "lowest_price": raw}), req=request(currency_id=currency_id))
                self.assertEqual(result.observation.lowest_listing_price, expected)
                self.assertIsInstance(result.observation.lowest_listing_price, Decimal)

    def test_noncanonical_prices_are_rejected(self):
        cases = (
            ("1", "$1"),
            ("1", "$1.2"),
            ("1", "$1,234.56"),
            ("3", "1.234,56€"),
            ("23", "¥1.00"),
            ("23", " ¥ 1.00"),
            ("1", "$ 1.00"),
        )
        for currency_id, raw in cases:
            with self.subTest(currency_id=currency_id, raw=raw):
                result, _ = execute(
                    response({"success": True, "lowest_price": raw}),
                    req=request(currency_id=currency_id),
                )
                self.assertEqual(result.code, FailureCode.PRICE_PARSE_ERROR)

    def test_currency_marker_contradiction_precedes_grammar_and_is_response_level(self):
        result, _ = execute(response({"success": True, "lowest_price": "garbage € $"}))
        self.assertEqual(result.code, FailureCode.CURRENCY_RESPONSE_MISMATCH)
        self.assertEqual(result.normalization_diagnostics[0].code, "CURRENCY_MARKER_CONTRADICTION")

    def test_section36_each_wire_field_covers_full_tri_state_matrix(self):
        field_indexes = {"lowest_price": 0, "median_price": 1, "volume": 2}
        field_valid_values = {
            "lowest_price": "$1.00",
            "median_price": "$2.00",
            "volume": "82",
        }
        cases = (
            ("absent", object(), NormalizationState.ABSENT, "FIELD_ABSENT", None),
            ("string", None, NormalizationState.VALID, None, "string"),
            ("empty", "", NormalizationState.UNPARSEABLE, "EMPTY_STRING", "string"),
            ("null", None, NormalizationState.UNPARSEABLE, "NULL_VALUE", "null"),
            ("number", 82, NormalizationState.UNPARSEABLE, "WRONG_JSON_TYPE", "integer"),
            ("bool", True, NormalizationState.UNPARSEABLE, "WRONG_JSON_TYPE", "boolean"),
            ("object", {}, NormalizationState.UNPARSEABLE, "WRONG_JSON_TYPE", "object"),
            ("array", [], NormalizationState.UNPARSEABLE, "WRONG_JSON_TYPE", "array"),
        )
        absent = cases[0][1]
        for field_name, index in field_indexes.items():
            for label, supplied, state, code, raw_type in cases:
                with self.subTest(field=field_name, case=label):
                    payload = {"success": True}
                    if field_name == "lowest_price":
                        payload["median_price"] = "$2.00"
                    else:
                        payload["lowest_price"] = "$1.00"
                    if supplied is not absent:
                        payload[field_name] = (
                            field_valid_values[field_name] if label == "string" else supplied
                        )
                    result, _ = execute(response(payload))
                    self.assertIsInstance(result, SteamQuoteSuccess)
                    diagnostic = result.normalization_diagnostics[index]
                    self.assertEqual(diagnostic.field_name, field_name)
                    self.assertEqual(diagnostic.state, state)
                    self.assertEqual(diagnostic.code, code)
                    self.assertEqual(diagnostic.raw_json_type, raw_type)

    def test_section36_price_grammar_required_matrix(self):
        valid_cases = (
            ("usd_positive", "1", "$123.45", Decimal("123.45")),
            ("usd_zero", "1", "$0.00", Decimal("0.00")),
            ("eur_decimal_positive", "3", "123,45€", Decimal("123.45")),
            ("eur_decimal_zero", "3", "0,00€", Decimal("0.00")),
            ("eur_whole_positive", "3", "123,--€", Decimal("123")),
            ("eur_whole_zero", "3", "0,--€", Decimal("0")),
            ("cny_positive", "23", "¥ 123.45", Decimal("123.45")),
            ("cny_zero", "23", "¥ 0.00", Decimal("0.00")),
        )
        for label, currency_id, raw, expected in valid_cases:
            with self.subTest(case=label):
                result, _ = execute(
                    response({"success": True, "lowest_price": raw}),
                    req=request(currency_id=currency_id),
                )
                self.assertIsInstance(result, SteamQuoteSuccess)
                self.assertEqual(result.observation.lowest_listing_price, expected)

        invalid_cases = (
            ("usd_close", "1", "$1.2"),
            ("usd_spacing", "1", "$ 1.00"),
            ("usd_unicode_lookalike", "1", "＄1.00"),
            ("usd_thousands", "1", "$1,234.56"),
            ("eur_decimal_close", "3", "1,2€"),
            ("eur_decimal_spacing", "3", "1,00 €"),
            ("eur_decimal_thousands", "3", "1.234,56€"),
            ("eur_whole_close", "3", "1,-€"),
            ("eur_whole_spacing", "3", "1,-- €"),
            ("eur_whole_thousands", "3", "1.234,--€"),
            ("cny_close", "23", "¥ 1.2"),
            ("cny_spacing", "23", "¥1.00"),
            ("cny_unicode_lookalike", "23", "￥ 1.00"),
            ("cny_thousands", "23", "¥ 1,234.56"),
        )
        for label, currency_id, raw in invalid_cases:
            with self.subTest(case=label):
                result, _ = execute(
                    response({"success": True, "lowest_price": raw}),
                    req=request(currency_id=currency_id),
                )
                self.assertEqual(result.code, FailureCode.PRICE_PARSE_ERROR)
                self.assertEqual(result.normalization_diagnostics[0].code, "PRICE_GRAMMAR_MISMATCH")

    def test_grammar_valid_volume_beyond_runtime_digit_limit_is_exact_int(self):
        raw = "1" * 4301
        expected = (10**4301 - 1) // 9
        with patch(
            "pycson.connectors.steam.normalization.pow", wraps=pow, create=True
        ) as decimal_power:
            result, _ = execute(
                response({"success": True, "lowest_price": "$1.00", "volume": raw})
            )
        # Structural evidence for balanced merges; no timing threshold.
        widths = [call.args[1] for call in decimal_power.call_args_list]
        self.assertTrue(widths)
        self.assertEqual(max(widths), (len(raw) + 1) // 2)
        self.assertIsInstance(result, SteamQuoteSuccess)
        self.assertIs(type(result.observation.reported_volume), int)
        self.assertEqual(result.observation.reported_volume, expected)
        self.assertEqual(result.normalization_diagnostics[2].state, NormalizationState.VALID)

    def test_section36_volume_grammar_required_matrix(self):
        valid_cases = (("zero", "0", 0), ("positive", "82", 82))
        for label, raw, expected in valid_cases:
            with self.subTest(case=label):
                result, _ = execute(
                    response({"success": True, "lowest_price": "$1.00", "volume": raw})
                )
                self.assertIsInstance(result, SteamQuoteSuccess)
                self.assertEqual(result.observation.reported_volume, expected)

        invalid_cases = (
            ("leading_zero", "082", "VOLUME_GRAMMAR_MISMATCH"),
            ("leading_space", " 82", "VOLUME_GRAMMAR_MISMATCH"),
            ("trailing_space", "82 ", "VOLUME_GRAMMAR_MISMATCH"),
            ("plus_sign", "+82", "VOLUME_GRAMMAR_MISMATCH"),
            ("minus_sign", "-1", "VOLUME_GRAMMAR_MISMATCH"),
            ("decimal", "82.0", "VOLUME_GRAMMAR_MISMATCH"),
            ("thousands", "1,000", "VOLUME_GRAMMAR_MISMATCH"),
            ("json_number", 82, "WRONG_JSON_TYPE"),
        )
        for label, raw, expected_code in invalid_cases:
            with self.subTest(case=label):
                result, _ = execute(
                    response({"success": True, "lowest_price": "$1.00", "volume": raw})
                )
                self.assertIsInstance(result, SteamQuoteSuccess)
                self.assertIsNone(result.observation.reported_volume)
                self.assertEqual(result.normalization_diagnostics[2].code, expected_code)

    def test_section36_partial_success_required_matrix(self):
        lowest_valid, _ = execute(response({"success": True, "lowest_price": "$1.00"}))
        self.assertIsInstance(lowest_valid, SteamQuoteSuccess)
        self.assertEqual(lowest_valid.observation.lowest_listing_price, Decimal("1.00"))
        self.assertIsNone(lowest_valid.observation.median_price)

        median_valid, _ = execute(response({"success": True, "median_price": "$2.00"}))
        self.assertIsInstance(median_valid, SteamQuoteSuccess)
        self.assertIsNone(median_valid.observation.lowest_listing_price)
        self.assertEqual(median_valid.observation.median_price, Decimal("2.00"))

        median_bad, _ = execute(
            response({"success": True, "lowest_price": "$1.00", "median_price": "bad"})
        )
        self.assertIsInstance(median_bad, SteamQuoteSuccess)
        self.assertEqual(median_bad.observation.lowest_listing_price, Decimal("1.00"))
        self.assertIsNone(median_bad.observation.median_price)

        lowest_bad, _ = execute(
            response({"success": True, "lowest_price": "bad", "median_price": "$2.00"})
        )
        self.assertIsInstance(lowest_bad, SteamQuoteSuccess)
        self.assertIsNone(lowest_bad.observation.lowest_listing_price)
        self.assertEqual(lowest_bad.observation.median_price, Decimal("2.00"))

        both_absent, _ = execute(response({"success": True}))
        self.assertEqual(both_absent.code, FailureCode.SEMANTIC_NO_QUOTE)

        both_bad, _ = execute(
            response({"success": True, "lowest_price": None, "median_price": ""})
        )
        self.assertEqual(both_bad.code, FailureCode.PRICE_PARSE_ERROR)

        bad_volume, _ = execute(
            response({"success": True, "lowest_price": "$1.00", "volume": "1,000"})
        )
        self.assertIsInstance(bad_volume, SteamQuoteSuccess)
        self.assertIsNone(bad_volume.observation.reported_volume)

        contradiction, _ = execute(
            response(
                {
                    "success": True,
                    "lowest_price": "1,00€",
                    "median_price": "$2.00",
                }
            )
        )
        self.assertEqual(contradiction.code, FailureCode.CURRENCY_RESPONSE_MISMATCH)
        self.assertIsNone(getattr(contradiction, "observation", None))

    def test_zero_price_and_volume_watchpoints_are_preserved(self):
        result, _ = execute(response({"success": True, "lowest_price": "$0.00", "volume": "0"}))
        self.assertEqual(result.observation.lowest_listing_price, Decimal("0.00"))
        self.assertIsNotNone(result.observation.lowest_listing_price)
        self.assertEqual(result.observation.reported_volume, 0)

    def test_exact_volume_grammar_and_nonblocking_failure(self):
        valid, _ = execute(response({"success": True, "lowest_price": "$1.00", "volume": "82"}))
        invalid, _ = execute(response({"success": True, "lowest_price": "$1.00", "volume": "1,000"}))
        self.assertEqual(valid.observation.reported_volume, 82)
        self.assertIsInstance(invalid, SteamQuoteSuccess)
        self.assertIsNone(invalid.observation.reported_volume)
        self.assertEqual(invalid.normalization_diagnostics[2].code, "VOLUME_GRAMMAR_MISMATCH")

    def test_money_gate_partial_success_and_no_effective_price(self):
        result, _ = execute(response({"success": True, "lowest_price": "bad", "median_price": "$2.00"}))
        self.assertIsInstance(result, SteamQuoteSuccess)
        self.assertIsNone(result.observation.lowest_listing_price)
        self.assertEqual(result.observation.median_price, Decimal("2.00"))
        self.assertFalse(hasattr(result.observation, "effective_price"))
        self.assertFalse(hasattr(result.observation, "merged_price"))

    def test_volume_alone_is_not_a_quote(self):
        result, _ = execute(response({"success": True, "volume": "82"}))
        self.assertEqual(result.code, FailureCode.SEMANTIC_NO_QUOTE)

    def test_unparseable_money_without_valid_money_is_price_parse_error(self):
        result, _ = execute(response({"success": True, "lowest_price": None, "median_price": ""}))
        self.assertEqual(result.code, FailureCode.PRICE_PARSE_ERROR)


class ConstructionAndBoundaryTests(unittest.TestCase):
    def test_identity_provenance_and_deterministic_id(self):
        req = request(canonical_item_key="caller-key", market_hash_name="raw market name")
        result, _ = execute(req=req, id_factory=lambda: "fixed-id")
        quote = result.observation
        self.assertEqual(quote.identity.canonical_item_key, "caller-key")
        self.assertEqual(quote.identity.source_item_name, "raw market name")
        self.assertIsNone(quote.identity.source_item_id)
        self.assertEqual(quote.observation.observation_id, "fixed-id")
        provenance = quote.observation.provenance
        self.assertEqual(
            (provenance.connector_name, provenance.connector_version, provenance.endpoint_id, provenance.parser_version, provenance.normalizer_version),
            ("steam", "1", ENDPOINT_ID, "1", "1"),
        )
        self.assertEqual(provenance.auth_mode, AuthMode.ANONYMOUS)
        self.assertIsNone(provenance.raw_payload_ref)

    def test_success_envelope_carries_observation_and_diagnostics(self):
        result, _ = execute()
        self.assertIsInstance(result, SteamQuoteSuccess)
        self.assertEqual(len(result.normalization_diagnostics), 3)
        self.assertEqual(result.attempt_count, 1)

    def test_failure_result_required_fields_and_immutability(self):
        result, _ = execute(req=request(appid="570"))
        self.assertIsInstance(result, FailureResult)
        for field in ("stage", "code", "endpoint_id", "request_identity_hash", "attempt_count", "http_status", "response_received_at", "occurred_at", "safe_message", "normalization_diagnostics"):
            self.assertTrue(hasattr(result, field))
        with self.assertRaises(FrozenInstanceError):
            result.code = FailureCode.TRANSPORT_ERROR  # type: ignore[misc]

    def test_no_raw_persistence_or_stale_fallback_surface(self):
        result, _ = execute()
        self.assertIsNone(result.observation.observation.provenance.raw_payload_ref)
        for name in ("raw_body", "raw_response", "cache", "stale_quote"):
            self.assertFalse(hasattr(result, name))

    def test_watchpoints_remain_explicit_and_bounded(self):
        self.assertEqual(Decimal("0.00"), Decimal(0))
        self.assertEqual(int("0"), 0)
        semantic, _ = execute(response({"success": False}))
        throttled, _ = execute(response(status=429, body=b"unknown body"))
        self.assertEqual(semantic.code, FailureCode.SEMANTIC_FAILURE)
        self.assertEqual(throttled.code, FailureCode.HTTP_429)
        self.assertEqual(request().appid, "730")
        self.assertEqual(AuthMode.ANONYMOUS.value, "ANONYMOUS")


if __name__ == "__main__":
    unittest.main()
