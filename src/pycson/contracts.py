"""
PYCSON R1 data contracts.

These are the canonical, connector-agnostic data shapes that everything
downstream of a connector (repository, engine, decision layers) is
allowed to depend on. A connector never hands raw API response data
directly to the engine; it must first be turned into one of these types.

Scope of this module (R1 V1, per ADR-0002 and the R1 contract debate):
  - Observation, ItemIdentity, QuoteObservation, MarketDepthObservation
  - Provenance, RawPayloadRef, compute_request_identity_hash
  - FreshnessPolicy, FreshnessAssessment, FreshnessStatus, Actionability,
    assess_freshness
  - AnalysisRun (schema only; no engine wiring yet)

Explicitly out of scope for R1 V1:
  - Steam HTTP fetching
  - BUFF integration
  - SQLite / any persistence backend
  - EV / risk / decision computation
  - A stale-override escape hatch (force=True / ignore_stale=True). None
    exists here and none should be added without a new, explicit decision
    (see test_r1_v1_has_no_stale_override_escape_hatch in the test suite).

Design invariants locked by the R1 contract debate:
  - Money is represented as Decimal, never float.
  - "No fact" is always None. A missing price is never 0.
  - datetime values must be timezone-aware UTC; a naive datetime raises.
  - Standard library only. No third-party dependencies.
  - canonical_item_key == source_item_name is a *Steam V1 connector
    convention*, not a generic ItemIdentity invariant. It is not enforced
    here.

Locked by the R1 contract debate:
  - R1 V1 does not reject best_bid > best_ask on a
    MarketDepthObservation. Observation records what the source reported;
    actionability belongs to a future assessment/validation layer.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from enum import Enum
from hashlib import sha256
from typing import Mapping, Optional, Sequence, Union

__all__ = [
    "SCHEMA_VERSION",
    "AuthMode",
    "RetentionState",
    "FreshnessStatus",
    "Actionability",
    "AnalysisRunStatus",
    "RawPayloadRef",
    "Provenance",
    "compute_request_identity_hash",
    "ItemIdentity",
    "Observation",
    "QuoteObservation",
    "MarketDepthObservation",
    "FreshnessPolicy",
    "FreshnessAssessment",
    "assess_freshness",
    "AnalysisRun",
]

SCHEMA_VERSION = "1"

_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")
_SHA256_HEX_RE = re.compile(r"^[0-9a-f]{64}$")

_FORBIDDEN_DESCRIPTOR_KEYS = frozenset(
    {
        "cookie",
        "authorization",
        "auth",
        "token",
        "session",
        "sessionid",
        "header",
        "headers",
        "nonce",
        "timestamp",
        "request_id",
        "request_uuid",
        "url",
        "raw_request",
    }
)


class AuthMode(str, Enum):
    AUTHENTICATED = "AUTHENTICATED"
    ANONYMOUS = "ANONYMOUS"
    UNKNOWN = "UNKNOWN"


class RetentionState(str, Enum):
    PERSISTED = "PERSISTED"
    DELETED = "DELETED"


class FreshnessStatus(str, Enum):
    FRESH = "FRESH"
    STALE = "STALE"
    FUTURE_TIMESTAMP = "FUTURE_TIMESTAMP"


class Actionability(str, Enum):
    ACTIONABLE = "ACTIONABLE"
    NON_ACTIONABLE = "NON_ACTIONABLE"


class AnalysisRunStatus(str, Enum):
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"


def _require_non_empty_str(value: object, field_name: str) -> None:
    if not isinstance(value, str) or value.strip() == "":
        raise ValueError(f"{field_name} must be a non-empty string, got {value!r}")


def _require_aware_utc(value: object, field_name: str) -> None:
    if not isinstance(value, datetime):
        raise ValueError(f"{field_name} must be a datetime, got {value!r}")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(
            f"{field_name} must be timezone-aware (UTC); naive datetimes are rejected"
        )
    if value.utcoffset() != timedelta(0):
        raise ValueError(f"{field_name} must have a UTC offset of exactly zero")


def _require_non_negative_decimal(value: Optional[Decimal], field_name: str) -> None:
    if value is None:
        return
    if not isinstance(value, Decimal):
        raise ValueError(f"{field_name} must be a Decimal or None, got {type(value)!r}")
    if value < 0:
        raise ValueError(f"{field_name} must be >= 0, got {value!r}")


def _require_non_negative_int(value: Optional[int], field_name: str) -> None:
    if value is None:
        return
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{field_name} must be an int or None, got {type(value)!r}")
    if value < 0:
        raise ValueError(f"{field_name} must be >= 0, got {value!r}")


def _require_currency(value: object) -> None:
    if not isinstance(value, str) or not _CURRENCY_RE.fullmatch(value):
        raise ValueError(
            "currency must be a 3-letter uppercase ASCII code (an ISO "
            "4217-style canonical representation; this module only "
            f"validates the [A-Z]{{3}} shape, not a currency registry), got {value!r}"
        )


def _require_mapping(value: object, field_name: str) -> None:
    if not isinstance(value, Mapping):
        raise ValueError(f"{field_name} must be a mapping, got {type(value)!r}")


@dataclass(frozen=True)
class RawPayloadRef:
    raw_payload_id: str
    content_sha256: str
    retention_state: RetentionState

    def __post_init__(self) -> None:
        _require_non_empty_str(self.raw_payload_id, "raw_payload_id")
        if not isinstance(self.content_sha256, str) or not _SHA256_HEX_RE.fullmatch(
            self.content_sha256
        ):
            raise ValueError(
                "content_sha256 must be a lowercase 64-character hex SHA-256 "
                f"digest, got {self.content_sha256!r}"
            )
        if not isinstance(self.retention_state, RetentionState):
            raise ValueError("retention_state must be a RetentionState")


@dataclass(frozen=True)
class Provenance:
    connector_name: str
    connector_version: str
    endpoint_id: str
    parser_version: str
    normalizer_version: str
    auth_mode: AuthMode
    request_identity_hash: str
    raw_payload_ref: Optional[RawPayloadRef] = None

    def __post_init__(self) -> None:
        _require_non_empty_str(self.connector_name, "connector_name")
        _require_non_empty_str(self.connector_version, "connector_version")
        _require_non_empty_str(self.endpoint_id, "endpoint_id")
        _require_non_empty_str(self.parser_version, "parser_version")
        _require_non_empty_str(self.normalizer_version, "normalizer_version")
        if not isinstance(self.auth_mode, AuthMode):
            raise ValueError("auth_mode must be an AuthMode")
        if not isinstance(self.request_identity_hash, str) or not _SHA256_HEX_RE.fullmatch(
            self.request_identity_hash
        ):
            raise ValueError(
                "request_identity_hash must be a lowercase 64-character hex "
                f"SHA-256 digest, got {self.request_identity_hash!r}"
            )
        if self.raw_payload_ref is not None and not isinstance(
            self.raw_payload_ref, RawPayloadRef
        ):
            raise ValueError("raw_payload_ref must be a RawPayloadRef or None")


def compute_request_identity_hash(
    descriptor: Mapping[str, Union[str, int, bool, None]]
) -> str:
    """
    Generic, connector-agnostic request-identity hashing algorithm.

    `descriptor` must already be a sanitized, connector-defined, explicitly
    allowlisted, secret-free semantic request descriptor (for example, for
    the Steam priceoverview endpoint: endpoint_id, source_item_name,
    currency, appid -- that specific allowlist belongs to Steam connector
    characterization, not to this generic module). This function does not
    decide what belongs in the descriptor. It only fixes the algorithm so
    the result is deterministic and reproducible:

        SHA-256(UTF-8(canonical_json(descriptor)))

    where canonical_json is `json.dumps(descriptor, sort_keys=True,
    separators=(",", ":"), ensure_ascii=False)`.

    As a defensive last resort (not the primary control -- the primary
    control is that connectors must build the descriptor from an explicit
    allowlist), this function rejects any descriptor key that
    case-insensitively matches a small denylist of values that must never
    be hashed as part of a request identity (cookie, authorization, token,
    nonce, timestamp, ...).
    """
    if not isinstance(descriptor, Mapping) or len(descriptor) == 0:
        raise ValueError("descriptor must be a non-empty mapping")

    for key, value in descriptor.items():
        if not isinstance(key, str):
            raise ValueError(f"descriptor keys must be strings, got {key!r}")
        if key.strip().lower() in _FORBIDDEN_DESCRIPTOR_KEYS:
            raise ValueError(
                f"descriptor key {key!r} is not allowed in a request identity "
                "descriptor (secret/volatile fields must never be hashed)"
            )
        if not isinstance(value, (str, int, bool)) and value is not None:
            raise ValueError(
                "descriptor values must be str, int, bool, or None; "
                f"got {type(value)!r} for key {key!r}"
            )

    canonical = json.dumps(
        descriptor, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return sha256(canonical.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class ItemIdentity:
    canonical_item_key: str
    source_item_name: str
    source_item_id: Optional[str] = None

    def __post_init__(self) -> None:
        _require_non_empty_str(self.canonical_item_key, "canonical_item_key")
        _require_non_empty_str(self.source_item_name, "source_item_name")
        if self.source_item_id is not None:
            _require_non_empty_str(self.source_item_id, "source_item_id")


@dataclass(frozen=True)
class Observation:
    observation_id: str
    source: str
    observed_at: datetime
    provenance: Provenance
    schema_version: str = SCHEMA_VERSION

    def __post_init__(self) -> None:
        _require_non_empty_str(self.observation_id, "observation_id")
        _require_non_empty_str(self.source, "source")
        _require_aware_utc(self.observed_at, "observed_at")
        if not isinstance(self.provenance, Provenance):
            raise ValueError("provenance must be a Provenance")
        _require_non_empty_str(self.schema_version, "schema_version")


@dataclass(frozen=True)
class QuoteObservation:
    observation: Observation
    identity: ItemIdentity
    currency: str
    lowest_listing_price: Optional[Decimal] = None
    median_price: Optional[Decimal] = None
    reported_volume: Optional[int] = None

    def __post_init__(self) -> None:
        if not isinstance(self.observation, Observation):
            raise ValueError("observation must be an Observation")
        if not isinstance(self.identity, ItemIdentity):
            raise ValueError("identity must be an ItemIdentity")
        _require_currency(self.currency)

        _require_non_negative_decimal(self.lowest_listing_price, "lowest_listing_price")
        _require_non_negative_decimal(self.median_price, "median_price")
        _require_non_negative_int(self.reported_volume, "reported_volume")

        if self.lowest_listing_price is None and self.median_price is None:
            raise ValueError(
                "QuoteObservation requires at least one monetary price "
                "(lowest_listing_price or median_price) to be non-None; "
                "reported_volume alone does not count as a price"
            )


@dataclass(frozen=True)
class MarketDepthObservation:
    observation: Observation
    identity: ItemIdentity
    currency: str
    best_bid: Optional[Decimal] = None
    best_ask: Optional[Decimal] = None
    listing_count: Optional[int] = None
    sample_size: Optional[int] = None

    def __post_init__(self) -> None:
        if not isinstance(self.observation, Observation):
            raise ValueError("observation must be an Observation")
        if not isinstance(self.identity, ItemIdentity):
            raise ValueError("identity must be an ItemIdentity")
        _require_currency(self.currency)

        _require_non_negative_decimal(self.best_bid, "best_bid")
        _require_non_negative_decimal(self.best_ask, "best_ask")
        _require_non_negative_int(self.listing_count, "listing_count")
        _require_non_negative_int(self.sample_size, "sample_size")

        if (
            self.best_bid is None
            and self.best_ask is None
            and self.listing_count is None
            and self.sample_size is None
        ):
            raise ValueError(
                "MarketDepthObservation requires at least one of best_bid, "
                "best_ask, listing_count, sample_size to be non-None"
            )

        # Locked by the R1 contract debate: best_bid > best_ask is not
        # rejected here. Observation records what the source reported;
        # actionability belongs to a future assessment/validation layer.


@dataclass(frozen=True)
class FreshnessPolicy:
    max_age: timedelta

    def __post_init__(self) -> None:
        if not isinstance(self.max_age, timedelta):
            raise ValueError("max_age must be a timedelta")
        if self.max_age <= timedelta(0):
            raise ValueError("max_age must be positive")


@dataclass(frozen=True)
class FreshnessAssessment:
    status: FreshnessStatus
    actionability: Actionability
    observed_at: datetime
    evaluated_at: datetime
    age: timedelta

    def __post_init__(self) -> None:
        _require_aware_utc(self.observed_at, "observed_at")
        _require_aware_utc(self.evaluated_at, "evaluated_at")


def assess_freshness(
    observed_at: datetime,
    policy: FreshnessPolicy,
    evaluated_at: datetime,
) -> FreshnessAssessment:
    """
    Pure, fail-closed freshness assessment.

    `evaluated_at` ("now") is always passed in explicitly rather than read
    from the system clock inside this function, so assessment stays
    deterministic and replayable. There is no ignore_stale / force
    override; a caller wanting different behavior needs an explicit new
    FreshnessPolicy, not a bypass flag.
    """
    _require_aware_utc(observed_at, "observed_at")
    _require_aware_utc(evaluated_at, "evaluated_at")
    if not isinstance(policy, FreshnessPolicy):
        raise ValueError("policy must be a FreshnessPolicy")

    age = evaluated_at - observed_at

    if observed_at > evaluated_at:
        status = FreshnessStatus.FUTURE_TIMESTAMP
        actionability = Actionability.NON_ACTIONABLE
    elif age > policy.max_age:
        status = FreshnessStatus.STALE
        actionability = Actionability.NON_ACTIONABLE
    else:
        status = FreshnessStatus.FRESH
        actionability = Actionability.ACTIONABLE

    return FreshnessAssessment(
        status=status,
        actionability=actionability,
        observed_at=observed_at,
        evaluated_at=evaluated_at,
        age=age,
    )


@dataclass(frozen=True)
class AnalysisRun:
    run_id: str
    started_at: datetime
    status: AnalysisRunStatus
    git_commit: str
    config_hash: str
    connector_versions: Mapping[str, str]
    parser_versions: Mapping[str, str]
    normalizer_versions: Mapping[str, str]
    engine_version: str
    input_observation_ids: Sequence[str]
    finished_at: Optional[datetime] = None
    output_decision_ids: Sequence[str] = ()

    def __post_init__(self) -> None:
        _require_non_empty_str(self.run_id, "run_id")
        _require_aware_utc(self.started_at, "started_at")
        if self.finished_at is not None:
            _require_aware_utc(self.finished_at, "finished_at")
            if self.finished_at < self.started_at:
                raise ValueError("finished_at cannot be before started_at")
        if not isinstance(self.status, AnalysisRunStatus):
            raise ValueError("status must be an AnalysisRunStatus")
        if self.status is AnalysisRunStatus.RUNNING and self.finished_at is not None:
            raise ValueError("RUNNING analysis runs must not have finished_at")
        if self.status in (AnalysisRunStatus.SUCCEEDED, AnalysisRunStatus.FAILED):
            if self.finished_at is None:
                raise ValueError(
                    "SUCCEEDED and FAILED analysis runs must have finished_at"
                )
        _require_non_empty_str(self.git_commit, "git_commit")
        _require_non_empty_str(self.config_hash, "config_hash")
        _require_mapping(self.connector_versions, "connector_versions")
        _require_mapping(self.parser_versions, "parser_versions")
        _require_mapping(self.normalizer_versions, "normalizer_versions")
        _require_non_empty_str(self.engine_version, "engine_version")

        if not isinstance(self.input_observation_ids, Sequence) or isinstance(
            self.input_observation_ids, (str, bytes)
        ):
            raise ValueError("input_observation_ids must be a sequence of strings")
        if (
            self.status is AnalysisRunStatus.SUCCEEDED
            and len(self.input_observation_ids) == 0
        ):
            raise ValueError("input_observation_ids must not be empty")
        for oid in self.input_observation_ids:
            _require_non_empty_str(oid, "input_observation_ids[*]")
