"""SQLite persistence for canonical observations (Repository layer).

This module implements the persistence semantics that the Steam V1 connector
contract (sections 23-25) and ADR-0002 lock but leave unimplemented:

  - A successful fetch is one evidence unit. The QuoteObservation and its
    normalization diagnostics are written in a single transaction; if the
    diagnostics cannot be written, the observation is not written either.
  - A failed fetch is evidence too. It is stored with its diagnostics even
    though no observation exists.
  - Evidence is append-only. UPDATE and DELETE on every evidence table are
    rejected by triggers inside the database, not only by this API.
  - Money is stored as exact decimal text and read back as Decimal. A missing
    value is NULL, never 0.
  - Timestamps are fixed-width UTC ISO-8601 text, so text order is time order.
  - No raw payloads and no authentication material are stored. Free-text
    fields that look like credentials are refused.

The database file is runtime state. Per ADR-0002 it lives outside the source
tree; this module never chooses a path on its own.

The layer depends only on ``pycson.contracts``. Connector result envelopes are
accepted structurally (see ``DiagnosticLike`` and ``FailureLike``), so no
connector package is imported here.

Standard library only.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Iterator, Mapping, Protocol, Sequence

from pycson.contracts import (
    AnalysisRun,
    AnalysisRunStatus,
    AuthMode,
    ItemIdentity,
    Observation,
    Provenance,
    QuoteObservation,
    RawPayloadRef,
    RetentionState,
)

__all__ = [
    "STORE_SCHEMA_VERSION",
    "DiagnosticLike",
    "DuplicateRecordError",
    "FailureLike",
    "RepositoryError",
    "SchemaVersionError",
    "SqliteObservationStore",
    "StoredDiagnostic",
    "StoredFailure",
]

STORE_SCHEMA_VERSION = "1"

# Window functions (used by the latest_quotes view) need SQLite 3.25+.
_MIN_SQLITE_VERSION = (3, 25, 0)

_DIAGNOSTIC_STATES = ("ABSENT", "VALID", "UNPARSEABLE")
_TERMINAL_RUN_STATUSES = (AnalysisRunStatus.SUCCEEDED, AnalysisRunStatus.FAILED)

# Third layer of the secret boundary (ADR-0001 invariant 7): free text that
# names a credential is never written to the evidence database.
_SECRET_LIKE = re.compile(
    r"authorization|bearer|cookie|steamloginsecure|sessionid|token|secret|password",
    re.IGNORECASE,
)

_SMALL_INT_DIGITS = 18


class RepositoryError(Exception):
    """The store refused an operation or found data it cannot represent."""


class DuplicateRecordError(RepositoryError):
    """A record with the same identifier is already stored."""


class SchemaVersionError(RepositoryError):
    """The database was created by a different store schema version."""


class DiagnosticLike(Protocol):
    field_name: str
    state: object
    code: str | None
    raw_text: str | None
    raw_json_type: str | None


class FailureLike(Protocol):
    stage: object
    code: object
    endpoint_id: str
    request_identity_hash: str | None
    attempt_count: int
    http_status: int | None
    response_received_at: datetime | None
    occurred_at: datetime
    safe_message: str | None
    normalization_diagnostics: Sequence[DiagnosticLike] | None


@dataclass(frozen=True, slots=True)
class StoredDiagnostic:
    field_name: str
    state: str
    code: str | None
    raw_text: str | None
    raw_json_type: str | None


@dataclass(frozen=True, slots=True)
class StoredFailure:
    failure_id: str
    source: str
    occurred_at: datetime
    stage: str
    code: str
    endpoint_id: str
    request_identity_hash: str | None
    attempt_count: int
    http_status: int | None
    response_received_at: datetime | None
    safe_message: str | None
    diagnostics: tuple[StoredDiagnostic, ...]


_EVIDENCE_TABLES = (
    "quote_observations",
    "normalization_diagnostics",
    "fetch_failures",
    "analysis_runs",
    "analysis_run_inputs",
    "analysis_run_outputs",
)

_SCHEMA_STATEMENTS = (
    """
    CREATE TABLE schema_meta (
        key   TEXT PRIMARY KEY,
        value TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE quote_observations (
        observation_seq       INTEGER PRIMARY KEY AUTOINCREMENT,
        observation_id        TEXT NOT NULL UNIQUE,
        source                TEXT NOT NULL,
        observed_at           TEXT NOT NULL,
        schema_version        TEXT NOT NULL,
        canonical_item_key    TEXT NOT NULL,
        source_item_name      TEXT NOT NULL,
        source_item_id        TEXT,
        currency              TEXT NOT NULL CHECK (length(currency) = 3),
        lowest_listing_price  TEXT,
        median_price          TEXT,
        reported_volume       TEXT,
        connector_name        TEXT NOT NULL,
        connector_version     TEXT NOT NULL,
        endpoint_id           TEXT NOT NULL,
        parser_version        TEXT NOT NULL,
        normalizer_version    TEXT NOT NULL,
        auth_mode             TEXT NOT NULL,
        request_identity_hash TEXT NOT NULL CHECK (length(request_identity_hash) = 64),
        raw_payload_id        TEXT,
        raw_payload_sha256    TEXT,
        raw_payload_retention TEXT,
        CHECK (lowest_listing_price IS NOT NULL OR median_price IS NOT NULL),
        CHECK ((raw_payload_id IS NULL) = (raw_payload_sha256 IS NULL)),
        CHECK ((raw_payload_id IS NULL) = (raw_payload_retention IS NULL))
    )
    """,
    """
    CREATE INDEX quote_observations_item_time
        ON quote_observations (source, canonical_item_key, currency, observed_at)
    """,
    """
    CREATE TABLE fetch_failures (
        failure_seq           INTEGER PRIMARY KEY AUTOINCREMENT,
        failure_id            TEXT NOT NULL UNIQUE,
        source                TEXT NOT NULL,
        occurred_at           TEXT NOT NULL,
        stage                 TEXT NOT NULL,
        code                  TEXT NOT NULL,
        endpoint_id           TEXT NOT NULL,
        request_identity_hash TEXT,
        attempt_count         INTEGER NOT NULL CHECK (attempt_count >= 0),
        http_status           INTEGER,
        response_received_at  TEXT,
        safe_message          TEXT
    )
    """,
    """
    CREATE TABLE normalization_diagnostics (
        diagnostic_seq INTEGER PRIMARY KEY AUTOINCREMENT,
        observation_id TEXT REFERENCES quote_observations (observation_id),
        failure_id     TEXT REFERENCES fetch_failures (failure_id),
        position       INTEGER NOT NULL CHECK (position >= 0),
        field_name     TEXT NOT NULL,
        state          TEXT NOT NULL CHECK (state IN ('ABSENT', 'VALID', 'UNPARSEABLE')),
        code           TEXT,
        raw_text       TEXT,
        raw_json_type  TEXT,
        CHECK ((observation_id IS NULL) <> (failure_id IS NULL)),
        UNIQUE (observation_id, position),
        UNIQUE (failure_id, position)
    )
    """,
    """
    CREATE TABLE analysis_runs (
        run_seq             INTEGER PRIMARY KEY AUTOINCREMENT,
        run_id              TEXT NOT NULL UNIQUE,
        started_at          TEXT NOT NULL,
        finished_at         TEXT NOT NULL,
        status              TEXT NOT NULL CHECK (status IN ('SUCCEEDED', 'FAILED')),
        git_commit          TEXT NOT NULL,
        config_hash         TEXT NOT NULL,
        engine_version      TEXT NOT NULL,
        connector_versions  TEXT NOT NULL,
        parser_versions     TEXT NOT NULL,
        normalizer_versions TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE analysis_run_inputs (
        run_id         TEXT NOT NULL REFERENCES analysis_runs (run_id),
        position       INTEGER NOT NULL CHECK (position >= 0),
        observation_id TEXT NOT NULL REFERENCES quote_observations (observation_id),
        PRIMARY KEY (run_id, position)
    )
    """,
    """
    CREATE TABLE analysis_run_outputs (
        run_id      TEXT NOT NULL REFERENCES analysis_runs (run_id),
        position    INTEGER NOT NULL CHECK (position >= 0),
        decision_id TEXT NOT NULL,
        PRIMARY KEY (run_id, position)
    )
    """,
    # The newest observation per (source, item, currency). Ties on the
    # timestamp are broken by insertion order.
    """
    CREATE VIEW latest_quotes AS
    SELECT observation_id, source, canonical_item_key, currency, observed_at,
           lowest_listing_price, median_price, reported_volume
    FROM (
        SELECT q.*,
               ROW_NUMBER() OVER (
                   PARTITION BY source, canonical_item_key, currency
                   ORDER BY observed_at DESC, observation_seq DESC
               ) AS recency_rank
        FROM quote_observations AS q
    )
    WHERE recency_rank = 1
    """,
)


def _append_only_triggers() -> tuple[str, ...]:
    statements = []
    for table in _EVIDENCE_TABLES:
        for action in ("UPDATE", "DELETE"):
            statements.append(
                f"""
                CREATE TRIGGER {table}_no_{action.lower()}
                BEFORE {action} ON {table}
                BEGIN
                    SELECT RAISE(ABORT, '{table} is append-only');
                END
                """
            )
    return tuple(statements)


def _utc_text(value: object, field_name: str) -> str:
    if not isinstance(value, datetime):
        raise RepositoryError(f"{field_name} must be a datetime")
    if value.tzinfo is None or value.utcoffset() != timedelta(0):
        raise RepositoryError(f"{field_name} must be timezone-aware UTC")
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds")


def _optional_utc_text(value: object, field_name: str) -> str | None:
    return None if value is None else _utc_text(value, field_name)


def _parse_utc(text: str) -> datetime:
    return datetime.fromisoformat(text).astimezone(timezone.utc)


def _decimal_text(value: Decimal | None, field_name: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, Decimal) or not value.is_finite():
        raise RepositoryError(f"{field_name} must be a finite Decimal or None")
    return str(value)


def _int_to_text(value: int | None, field_name: str) -> str | None:
    """Exact decimal text of a non-negative int.

    The connector accepts volume strings of any length, so the store must be
    able to write them back. ``str(int)`` refuses very large integers, hence
    the divide-and-conquer conversion above ``_SMALL_INT_DIGITS`` digits.
    """
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise RepositoryError(f"{field_name} must be a non-negative int or None")
    base = 10**_SMALL_INT_DIGITS
    if value < base:
        return str(value)
    powers = [base]  # powers[i] == 10 ** (_SMALL_INT_DIGITS * 2**i)
    while powers[-1] * powers[-1] <= value:
        powers.append(powers[-1] * powers[-1])

    def convert(number: int, level: int) -> str:
        if level < 0:
            return str(number)
        high, low = divmod(number, powers[level])
        if high == 0:
            return convert(low, level - 1)
        width = _SMALL_INT_DIGITS * 2**level
        return convert(high, level - 1) + convert(low, level - 1).rjust(width, "0")

    return convert(value, len(powers) - 1)


def _text_to_int(text: str | None) -> int | None:
    if text is None:
        return None
    if not (text.isascii() and text.isdigit()):
        raise RepositoryError("stored integer text is not a digit string")

    def convert(start: int, end: int) -> int:
        width = end - start
        if width <= _SMALL_INT_DIGITS:
            return int(text[start:end], 10)
        middle = start + width // 2
        return convert(start, middle) * 10 ** (end - middle) + convert(middle, end)

    return convert(0, len(text))


def _enum_text(value: object) -> str:
    text = getattr(value, "value", value)
    if not isinstance(text, str) or text == "":
        raise RepositoryError("expected an enum member or a non-empty string")
    return text


def _safe_free_text(value: str | None, field_name: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise RepositoryError(f"{field_name} must be a string or None")
    if _SECRET_LIKE.search(value):
        raise RepositoryError(
            f"{field_name} looks like authentication material and is not persisted"
        )
    return value


def _versions_json(value: Mapping[str, str], field_name: str) -> str:
    if not all(isinstance(k, str) and isinstance(v, str) for k, v in value.items()):
        raise RepositoryError(f"{field_name} must map strings to strings")
    return json.dumps(dict(value), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


class SqliteObservationStore:
    """Append-only evidence store backed by one SQLite database file."""

    def __init__(self, path: str | os.PathLike[str]) -> None:
        if sqlite3.sqlite_version_info < _MIN_SQLITE_VERSION:
            raise RepositoryError("SQLite 3.25 or newer is required")
        try:
            self._connection = sqlite3.connect(os.fspath(path), isolation_level=None)
        except sqlite3.Error as exc:
            raise RepositoryError(f"cannot open the database: {exc}") from exc
        self._connection.row_factory = sqlite3.Row
        try:
            self._connection.execute("PRAGMA foreign_keys = ON")
            # REPLACE-style conflict handling must fire the DELETE triggers too.
            self._connection.execute("PRAGMA recursive_triggers = ON")
            self._initialise_schema()
        except BaseException:
            self._connection.close()
            raise

    def __enter__(self) -> "SqliteObservationStore":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def close(self) -> None:
        self._connection.close()

    # ------------------------------------------------------------------ schema

    def _initialise_schema(self) -> None:
        has_meta = self._connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'schema_meta'"
        ).fetchone()
        if has_meta is None:
            objects = self._connection.execute(
                "SELECT COUNT(*) FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"
            ).fetchone()[0]
            if objects:
                raise SchemaVersionError("the database is not a PYCSON evidence store")
            with self._transaction():
                for statement in _SCHEMA_STATEMENTS + _append_only_triggers():
                    self._connection.execute(statement)
                self._connection.execute(
                    "INSERT INTO schema_meta (key, value) VALUES ('schema_version', ?)",
                    (STORE_SCHEMA_VERSION,),
                )
            return
        row = self._connection.execute(
            "SELECT value FROM schema_meta WHERE key = 'schema_version'"
        ).fetchone()
        found = None if row is None else row["value"]
        if found != STORE_SCHEMA_VERSION:
            raise SchemaVersionError(
                f"store schema version {found!r} is not supported "
                f"(expected {STORE_SCHEMA_VERSION!r}); no automatic migration is performed"
            )

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        self._connection.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            if self._connection.in_transaction:
                self._connection.execute("ROLLBACK")
            raise
        self._connection.execute("COMMIT")

    # ------------------------------------------------------------------ writes

    def save_quote_success(
        self, observation: QuoteObservation, diagnostics: Sequence[DiagnosticLike]
    ) -> None:
        """Persist an observation and its diagnostics as one atomic unit."""
        if not isinstance(observation, QuoteObservation):
            raise RepositoryError("observation must be a QuoteObservation")
        base = observation.observation
        provenance = base.provenance
        raw = provenance.raw_payload_ref
        row = {
            "observation_id": base.observation_id,
            "source": base.source,
            "observed_at": _utc_text(base.observed_at, "observed_at"),
            "schema_version": base.schema_version,
            "canonical_item_key": observation.identity.canonical_item_key,
            "source_item_name": observation.identity.source_item_name,
            "source_item_id": observation.identity.source_item_id,
            "currency": observation.currency,
            "lowest_listing_price": _decimal_text(
                observation.lowest_listing_price, "lowest_listing_price"
            ),
            "median_price": _decimal_text(observation.median_price, "median_price"),
            "reported_volume": _int_to_text(observation.reported_volume, "reported_volume"),
            "connector_name": provenance.connector_name,
            "connector_version": provenance.connector_version,
            "endpoint_id": provenance.endpoint_id,
            "parser_version": provenance.parser_version,
            "normalizer_version": provenance.normalizer_version,
            "auth_mode": provenance.auth_mode.value,
            "request_identity_hash": provenance.request_identity_hash,
            "raw_payload_id": None if raw is None else raw.raw_payload_id,
            "raw_payload_sha256": None if raw is None else raw.content_sha256,
            "raw_payload_retention": None if raw is None else raw.retention_state.value,
        }
        diagnostic_rows = self._diagnostic_rows(diagnostics)
        columns = ", ".join(row)
        placeholders = ", ".join(f":{name}" for name in row)
        with self._guarded_transaction(
            "observation", base.observation_id, "quote_observations.observation_id"
        ):
            self._connection.execute(
                f"INSERT INTO quote_observations ({columns}) VALUES ({placeholders})", row
            )
            self._insert_diagnostics("observation_id", base.observation_id, diagnostic_rows)

    def save_fetch_failure(self, *, failure_id: str, source: str, failure: FailureLike) -> None:
        """Persist a classified failure and whatever diagnostics it carries."""
        for name, value in (("failure_id", failure_id), ("source", source)):
            if not isinstance(value, str) or value.strip() == "":
                raise RepositoryError(f"{name} must be a non-empty string")
        attempt_count = failure.attempt_count
        if isinstance(attempt_count, bool) or not isinstance(attempt_count, int):
            raise RepositoryError("attempt_count must be an int")
        row = {
            "failure_id": failure_id,
            "source": source,
            "occurred_at": _utc_text(failure.occurred_at, "occurred_at"),
            "stage": _enum_text(failure.stage),
            "code": _enum_text(failure.code),
            "endpoint_id": failure.endpoint_id,
            "request_identity_hash": failure.request_identity_hash,
            "attempt_count": attempt_count,
            "http_status": failure.http_status,
            "response_received_at": _optional_utc_text(
                failure.response_received_at, "response_received_at"
            ),
            "safe_message": _safe_free_text(failure.safe_message, "safe_message"),
        }
        diagnostic_rows = self._diagnostic_rows(failure.normalization_diagnostics or ())
        columns = ", ".join(row)
        placeholders = ", ".join(f":{name}" for name in row)
        with self._guarded_transaction("failure", failure_id, "fetch_failures.failure_id"):
            self._connection.execute(
                f"INSERT INTO fetch_failures ({columns}) VALUES ({placeholders})", row
            )
            self._insert_diagnostics("failure_id", failure_id, diagnostic_rows)

    def save_analysis_run(self, run: AnalysisRun) -> None:
        """Persist a finished run. Every input must already be a stored observation."""
        if not isinstance(run, AnalysisRun):
            raise RepositoryError("run must be an AnalysisRun")
        if run.status not in _TERMINAL_RUN_STATUSES:
            raise RepositoryError(
                "only finished runs are persisted; the evidence store is append-only"
            )
        row = {
            "run_id": run.run_id,
            "started_at": _utc_text(run.started_at, "started_at"),
            "finished_at": _utc_text(run.finished_at, "finished_at"),
            "status": run.status.value,
            "git_commit": run.git_commit,
            "config_hash": run.config_hash,
            "engine_version": run.engine_version,
            "connector_versions": _versions_json(run.connector_versions, "connector_versions"),
            "parser_versions": _versions_json(run.parser_versions, "parser_versions"),
            "normalizer_versions": _versions_json(run.normalizer_versions, "normalizer_versions"),
        }
        columns = ", ".join(row)
        placeholders = ", ".join(f":{name}" for name in row)
        with self._guarded_transaction("analysis run", run.run_id, "analysis_runs.run_id"):
            self._connection.execute(
                f"INSERT INTO analysis_runs ({columns}) VALUES ({placeholders})", row
            )
            self._connection.executemany(
                "INSERT INTO analysis_run_inputs (run_id, position, observation_id) "
                "VALUES (?, ?, ?)",
                [(run.run_id, i, oid) for i, oid in enumerate(run.input_observation_ids)],
            )
            self._connection.executemany(
                "INSERT INTO analysis_run_outputs (run_id, position, decision_id) "
                "VALUES (?, ?, ?)",
                [(run.run_id, i, did) for i, did in enumerate(run.output_decision_ids)],
            )

    @contextmanager
    def _guarded_transaction(
        self, kind: str, identifier: str, identity_column: str
    ) -> Iterator[None]:
        try:
            with self._transaction():
                yield
        except sqlite3.IntegrityError as exc:
            message = str(exc)
            if message == f"UNIQUE constraint failed: {identity_column}":
                raise DuplicateRecordError(f"{kind} {identifier!r} is already stored") from exc
            raise RepositoryError(f"{kind} {identifier!r} was rejected: {message}") from exc
        except sqlite3.Error as exc:
            raise RepositoryError(f"{kind} {identifier!r} could not be stored: {exc}") from exc

    def _diagnostic_rows(
        self, diagnostics: Sequence[DiagnosticLike]
    ) -> list[tuple[int, str, str, str | None, str | None, str | None]]:
        rows = []
        for position, diagnostic in enumerate(diagnostics):
            state = _enum_text(diagnostic.state)
            if state not in _DIAGNOSTIC_STATES:
                raise RepositoryError(f"unknown normalization state {state!r}")
            if not isinstance(diagnostic.field_name, str) or diagnostic.field_name == "":
                raise RepositoryError("diagnostic field_name must be a non-empty string")
            rows.append(
                (
                    position,
                    diagnostic.field_name,
                    state,
                    diagnostic.code,
                    _safe_free_text(diagnostic.raw_text, "diagnostic raw_text"),
                    diagnostic.raw_json_type,
                )
            )
        return rows

    def _insert_diagnostics(self, owner_column: str, owner_id: str, rows: list[tuple]) -> None:
        self._connection.executemany(
            f"INSERT INTO normalization_diagnostics "
            f"({owner_column}, position, field_name, state, code, raw_text, raw_json_type) "
            f"VALUES (?, ?, ?, ?, ?, ?, ?)",
            [(owner_id, *row) for row in rows],
        )

    # ------------------------------------------------------------------- reads

    def get_quote(self, observation_id: str) -> QuoteObservation | None:
        row = self._connection.execute(
            "SELECT * FROM quote_observations WHERE observation_id = ?", (observation_id,)
        ).fetchone()
        return None if row is None else self._quote_from_row(row)

    def latest_quote(
        self, *, source: str, canonical_item_key: str, currency: str
    ) -> QuoteObservation | None:
        """The newest stored observation for one item. Freshness is not judged here."""
        row = self._connection.execute(
            "SELECT q.* FROM quote_observations AS q "
            "JOIN latest_quotes AS l ON l.observation_id = q.observation_id "
            "WHERE l.source = ? AND l.canonical_item_key = ? AND l.currency = ?",
            (source, canonical_item_key, currency),
        ).fetchone()
        return None if row is None else self._quote_from_row(row)

    def quote_history(
        self, *, source: str, canonical_item_key: str, currency: str
    ) -> tuple[QuoteObservation, ...]:
        """Every stored observation for one item, oldest first."""
        rows = self._connection.execute(
            "SELECT * FROM quote_observations "
            "WHERE source = ? AND canonical_item_key = ? AND currency = ? "
            "ORDER BY observed_at, observation_seq",
            (source, canonical_item_key, currency),
        ).fetchall()
        return tuple(self._quote_from_row(row) for row in rows)

    def diagnostics_for_observation(self, observation_id: str) -> tuple[StoredDiagnostic, ...]:
        return self._diagnostics("observation_id", observation_id)

    def failures(self) -> tuple[StoredFailure, ...]:
        """Every stored failure, in the order it was written."""
        rows = self._connection.execute(
            "SELECT * FROM fetch_failures ORDER BY failure_seq"
        ).fetchall()
        return tuple(
            StoredFailure(
                failure_id=row["failure_id"],
                source=row["source"],
                occurred_at=_parse_utc(row["occurred_at"]),
                stage=row["stage"],
                code=row["code"],
                endpoint_id=row["endpoint_id"],
                request_identity_hash=row["request_identity_hash"],
                attempt_count=row["attempt_count"],
                http_status=row["http_status"],
                response_received_at=(
                    None
                    if row["response_received_at"] is None
                    else _parse_utc(row["response_received_at"])
                ),
                safe_message=row["safe_message"],
                diagnostics=self._diagnostics("failure_id", row["failure_id"]),
            )
            for row in rows
        )

    def get_analysis_run(self, run_id: str) -> AnalysisRun | None:
        row = self._connection.execute(
            "SELECT * FROM analysis_runs WHERE run_id = ?", (run_id,)
        ).fetchone()
        if row is None:
            return None
        inputs = self._connection.execute(
            "SELECT observation_id FROM analysis_run_inputs WHERE run_id = ? ORDER BY position",
            (run_id,),
        ).fetchall()
        outputs = self._connection.execute(
            "SELECT decision_id FROM analysis_run_outputs WHERE run_id = ? ORDER BY position",
            (run_id,),
        ).fetchall()
        return self._rebuild(
            lambda: AnalysisRun(
                run_id=row["run_id"],
                started_at=_parse_utc(row["started_at"]),
                finished_at=_parse_utc(row["finished_at"]),
                status=AnalysisRunStatus(row["status"]),
                git_commit=row["git_commit"],
                config_hash=row["config_hash"],
                connector_versions=json.loads(row["connector_versions"]),
                parser_versions=json.loads(row["parser_versions"]),
                normalizer_versions=json.loads(row["normalizer_versions"]),
                engine_version=row["engine_version"],
                input_observation_ids=tuple(r["observation_id"] for r in inputs),
                output_decision_ids=tuple(r["decision_id"] for r in outputs),
            )
        )

    def counts(self) -> dict[str, int]:
        """Row counts of the evidence tables."""
        return {
            table: self._connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in _EVIDENCE_TABLES
        }

    def _diagnostics(self, owner_column: str, owner_id: str) -> tuple[StoredDiagnostic, ...]:
        rows = self._connection.execute(
            f"SELECT field_name, state, code, raw_text, raw_json_type "
            f"FROM normalization_diagnostics WHERE {owner_column} = ? ORDER BY position",
            (owner_id,),
        ).fetchall()
        return tuple(StoredDiagnostic(*row) for row in rows)

    def _quote_from_row(self, row: sqlite3.Row) -> QuoteObservation:
        def build() -> QuoteObservation:
            raw_ref = None
            if row["raw_payload_id"] is not None:
                raw_ref = RawPayloadRef(
                    raw_payload_id=row["raw_payload_id"],
                    content_sha256=row["raw_payload_sha256"],
                    retention_state=RetentionState(row["raw_payload_retention"]),
                )
            lowest = row["lowest_listing_price"]
            median = row["median_price"]
            return QuoteObservation(
                observation=Observation(
                    observation_id=row["observation_id"],
                    source=row["source"],
                    observed_at=_parse_utc(row["observed_at"]),
                    provenance=Provenance(
                        connector_name=row["connector_name"],
                        connector_version=row["connector_version"],
                        endpoint_id=row["endpoint_id"],
                        parser_version=row["parser_version"],
                        normalizer_version=row["normalizer_version"],
                        auth_mode=AuthMode(row["auth_mode"]),
                        request_identity_hash=row["request_identity_hash"],
                        raw_payload_ref=raw_ref,
                    ),
                    schema_version=row["schema_version"],
                ),
                identity=ItemIdentity(
                    canonical_item_key=row["canonical_item_key"],
                    source_item_name=row["source_item_name"],
                    source_item_id=row["source_item_id"],
                ),
                currency=row["currency"],
                lowest_listing_price=None if lowest is None else Decimal(lowest),
                median_price=None if median is None else Decimal(median),
                reported_volume=_text_to_int(row["reported_volume"]),
            )

        return self._rebuild(build)

    @staticmethod
    def _rebuild(factory):
        try:
            return factory()
        except RepositoryError:
            raise
        except (ValueError, ArithmeticError, KeyError, TypeError) as exc:
            raise RepositoryError(f"a stored row no longer satisfies its contract: {exc}") from exc
