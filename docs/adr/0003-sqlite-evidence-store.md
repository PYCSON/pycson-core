# ADR-0003: SQLite Evidence Store

- Status: Accepted (owner-approved)
- Date: 2026-12-14
- Related: ADR-0001 (invariants 4, 7, 8, 11, 12), ADR-0002 (sections 5, 10, 11),
  Steam V1 connector contract (sections 23-25)

## Context

The Steam V1 connector contract requires that a quote and its normalization
diagnostics share one durable lifecycle, that a classified failure is kept even
when no observation exists, and that no authentication material is persisted.
It deliberately left the table design to the Repository phase. ADR-0001 requires
every execution to have an AnalysisRun that can be replayed from persisted
observations. Until now nothing was persisted.

## Decision

1. **SQLite, standard library only.** One database file per runtime directory,
   opened through `pycson.repository.sqlite_store`. The caller always supplies the
   path; the store never picks one, and tooling refuses a path inside the source
   tree (ADR-0002 section 5).
2. **Append-only evidence.** Observations, diagnostics, failures and analysis
   runs are inserted once. Triggers in the database reject every `UPDATE` and
   `DELETE` on these tables, so the rule holds for any client, not only this API.
   A correction is a new row.
3. **One transaction per evidence unit.** A successful fetch writes the
   observation and its diagnostics together or not at all. A failed fetch writes
   the failure and its diagnostics together.
4. **Exact values.** Money is decimal text and comes back as `Decimal`. Volumes
   are integer text of any length. A missing fact is `NULL`. Timestamps are
   fixed-width UTC ISO-8601 text, so text order is time order.
5. **Runs reference stored observations.** An AnalysisRun is written when it has
   finished (SUCCEEDED or FAILED). Its inputs are foreign keys to stored
   observations, which is what makes replay possible.
6. **Secret boundary.** There are no columns for headers, request URLs or
   payload bodies. Free-text fields that name a credential are refused and the
   transaction is rolled back.
7. **No silent migration.** The schema version is stored in the file. A file
   with another version, or a file that is not an evidence store, is not opened.

## Consequences

- `MarketDepthObservation` has no table yet. It gets one when the first
  connector produces depth observations (ADR-0002 section 6).
- A retention policy that deletes rows needs a schema change and a new ADR;
  the tombstone rule of ADR-0002 section 11 applies.
- Raw payload storage is still not implemented.
- "What is the newest quote for this item" has one answer: the `latest_quotes`
  view, which orders by observation time and breaks ties by insertion order.
  Freshness is judged by the caller with `assess_freshness`, never by the store.
