# PYCSON Reconstruction — Current State

Last updated 23 December 2026

## Market research and code recovery

[3.13 third-order optimization and seven-day price replay](../research/pycson30/milestones/2026-12-23-pycson-3.13/README.md) retests 1,190,110 paired-universe assets. All six low-wear Falak inputs from the previous basket disappeared from the matched sample. Eight independent groups remain below zero after adding 1,062 provisional singleton offers. Seven-day price-only accumulation saves money in matched windows, but fails to demonstrate persistent profit. The offline report supports manual quotes in five currencies. The 3.9 collector remains unchanged.

[3.12 paired procurement and time inventory](../research/pycson30/milestones/2026-12-23-pycson-3.12/README.md) matches public offers for the same physical inputs across two venues. Three overlapping examples show lower modeled procurement costs, dependent on one Falak price band. Only 12 distinct inputs occupy the 30 positions. Archived third-order stress does not support sustained profitability. No orders placed. The 3.9 collector remains unchanged. The 3.12 reader is offline.

[3.11 collection independence and replenishment](../research/pycson30/milestones/2026-12-23-pycson-3.11/README.md) extends the same-day sample to 14 paired panels and eight grades. All 112 standard-cost ceilings remain negative. With Prisma 2 removed, a Spectrum / Wildfire candidate is within $0.004 of the overall upper bound. An optimistic pooled exit also fails to cover fixed charges. The first feasible incremental drop on newly seen or repriced materials is 16% on a half-point grid. This is a hypothetical sensitivity test. Use the 3.9 collector as before, then run the offline checker for second- and third-order depth. No executions or personal reports are published.

[3.10 joint baskets and repeat-output risk](../research/pycson30/milestones/2026-12-23-pycson-3.10/README.md) found pairs of ten distinct inputs per basket with no overlap under low-fee assumptions. All 88 standard-cost bounds remain negative. All 11 panels still require Prisma 2 in every positive low-cost basket. Even after reoptimization, the combined upper bound falls below zero if repeated Prisma 2 outputs incur a 5% discount on the second unit, conditional on two individually positive baskets. The discount is a scenario. The 3.9 collector remains unchanged. The new offline reader checks actual order capacity in cumulative files.

[3.9 independent mixes](../research/pycson30/milestones/2026-12-23-pycson-3.9/README.md) adds cross-collection inventory refresh, conservative pricing bounds and a disjoint-capital replay. All 64 public panel/grade cases had negative single-turn full-cost bounds without Arabesque or Tec-9 exposure. The optimistic two-panel union cannot fund a profitable positive-increment sequence under the specified stress model. No fill, daily frequency or live P&L claim. The public runner uses reindexed fixtures.

[The 3.8.1 market lab](../research/pycson30/README.md) is now maintained in core. The [history index](../research/pycson30/HISTORY.md) maps the sixteen earlier December research updates to their final documents. The original collector releases are identified by digest. Rebuild into a separate runtime directory as described in [ADR-0004](adr/0004-december-research-in-core.md).

The research prototype now deduplicates cross-snapshot listings, handles stale and conflicting prices, and pauses paper publication after incomplete collection. The 3.8 lab tests single and joint input price thresholds and hardware-independent offline replay. The [3.8 study](../research/pycson30/milestones/2026-12-23-pycson-3.8/README.md) found a positive platform estimate after removing one scarce input. It did not demonstrate a positive funded exit. Next, measure repeated eligible demand and replenishment in alternative collections, then reprice after actual settlement delays. No execution is enabled.

[3.8.1](../research/pycson30/milestones/2026-12-23-pycson-3.8.1/README.md) bounds the value of sequential reuse of a single deposit. With the old pivot removed, the other 1,792 items support at most $4.06850 in aggregate platform gains in the fixed-supply model. A second public comparison found no qualifying one- or two-slot alert among the frozen rules. Confirm replenishment on a continuous sample before projecting frequency.

## Steam reconstruction as of 14 December 2026

The market lab uses a separate dataset. The following status and remaining decision apply specifically to the Steam-first pipeline.

Current milestone: Offline closed loop — LANDED. Connector → Observation → SQLite evidence store →
trade-up engine → AnalysisRun replay, on sample responses. Mechanical tests PASS; no live run is recorded.

Validated capabilities:
- R0 Bootstrap — CLOSED
- ADR-0001 — ACCEPTED
- ADR-0002 — ACCEPTED
- Repository Governance — LOCKED
- Steam-first product decision — LOCKED
- R1 Data Contracts — CLOSED / PASS
  (canonical implementation commit: 466eb16024d23763ef2ef5476c062557a664f449)
- Steam V1 connector implementation — LANDED (commit cec655e)
- ADR-0003 (SQLite evidence store) — ACCEPTED
- Repository persistence — LANDED (`repository/sqlite_store.py`): observations, normalization
  diagnostics, classified failures and analysis runs; append-only
- Trade-up engine — LANDED (`engine/tradeup.py`) as a new implementation for ten-input contracts under
  the current rules; cross-checked against the research reference model. No legacy code was migrated.
- One-shot offline demo — LANDED (`python -m pycson.cli.demo`)
- Core test suite — PASS offline; CI runs it with the secret scanner and the demo
- Live real-run of the Steam connector — NOT DONE
- BUFF integration — NOT STARTED
- Scheduler / background polling — OUT OF V1

Human Gate decisions:
- 2026-12-14 — the owner made this repository public (ADR-0002 section 4).
- 2026-12-14 — the owner approved the Repository phase, the engine and the offline demo.

Outside the canonical pipeline: `research/pycson-scan/` is a research prototype. It is not governed by
the contract-first process and nothing in `src/pycson` imports it.

Current blocker: None

Next human-approved task: not yet set. The candidate is a recorded live
real-run of the Steam V1 connector through the store and the engine. It is not
authorized until the owner approves it.

Latest relevant Anchor: Legacy A0 remains the historical baseline. No
Reconstruction Anchor exists yet.

## Steam V1 Connector

### Design status

- Steam Characterization Round 2: CLOSED / PASS
- Round 3A — normalization states, partial-success rules, durable diagnostics: LOCKED
- Round 3B — currency identity / request-policy boundary: LOCKED
- Round 3C — exact price/volume lexical grammar: CLOSED / PASS
- Round 3D — timestamps, request identity, failure model: CLOSED / PASS
- Round 3E — cross-contract conflict audit: CLOSED / PASS

Closure does not rely on an authenticated-vs-anonymous equivalence claim.

The previous browser A/B material with ambiguous mode-to-request binding is
excluded from canonical closure evidence.

### Implementation status

- Steam V1 connector implementation: LANDED (commit cec655e)
- Steam normalization implementation: LANDED (commit cec655e)
- normalization diagnostics persistence: LANDED (stored with the observation or the failure)
- Repository persistence implementation for this connector: LANDED
- EV integration from the canonical Steam connector: LANDED offline, on sample responses only
- scheduler/background polling: OUT OF V1

The connector passes its offline test suite (mocked transport). No live
real-run is recorded in this repository yet, and no production-readiness
claim is made.

### V1 design boundary

V1 is a manual one-shot anonymous/public Steam quote path.

Current V1 request policy:

- appid must be explicitly `"730"`
- currency must be explicitly one of `"1"`, `"3"`, `"23"`
- no implicit Steam currency default
- no automatic retries
- no automatic redirects
- no stale-cache substitution
- authenticated transport is not part of the V1 contract

### Non-blocking known unknowns

- literal zero-price source semantics
- literal zero-volume source semantics
- live `success:false` response shape/conditions
- exact current HTTP 429 body/headers
- authenticated `priceoverview` behavior
- semantic meaning of Steam `volume`

These are capture-if-encountered watchpoints and do not block V1 implementation.

### Evidence-integrity note

Do not promote a specific nonexistent-item response body to verified live
characterization unless its underlying probe record is attached and reviewed.

The design rule that V1 does not pre-validate market item existence does not
depend on any specific nonexistent-item response.

### Current blocker

None at the design-contract level.

### Next human-approved task

Not yet set (see top of this file). The contract, implementation
specification, connector implementation and persistence steps are complete.

### Reconstruction Anchor

No reconstruction Anchor has been triggered yet.

The offline closed loop does not satisfy the Anchor trigger: A1 needs real
Steam data and runtime evidence (ADR-0002 section 9).
