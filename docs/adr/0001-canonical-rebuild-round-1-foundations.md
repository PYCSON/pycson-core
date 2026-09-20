# ADR-0001: PYCSON Canonical Rebuild — Round 1 Foundations

Status: Accepted
Date: 2026-09-20

Historical Audit: CLOSED
A0: CLOSED
Pre-Debate Gate: COMPLETE
Architecture Round 1: CLOSED
Reconstruction implementation: NOT STARTED


## Context

历史审计（PYCSON Reconstruction Baseline v1.1，frozen 2026-09-16）
确认：

trade-up / EV 的核心计算逻辑和多条关键路径具有真实实现与验证证据，
但尚不足以视为完整、生产级、所有边界已验证的 canonical engine。

旧仓库包含 V430–V435 等大量历史 stage / review / footprint 遗产，
且未形成稳定、长期可靠、自动运行的真实数据 → 分析 → 决策 canonical
closed loop。

决定不在旧树上继续修补。

新仓库作为 canonical Reconstruction implementation workspace；
旧树冻结作为 evidence / source pool。


## Decision

### Architecture Invariants

1. Clean canonical repo.

2. Frozen legacy evidence/source pool.

3. Characterization before migration.

4. Data flow:
   Connector → Observation → Repository → Engine.

5. Facts are separated from interpretations.

6. Freshness is fail-closed.
   Stale market observations are NON_ACTIONABLE by default.
   Overrides must be explicit and recorded.

7. Three-layer secret protection:
   storage / Git / persistence.

   Provenance and raw payload storage must not persist cookies,
   tokens, session secrets, or other authentication material.

8. Runtime decisions → structured DB / log.

9. Architecture decisions → bounded ADR.

10. AI discussion itself is not a project artifact.

11. Every execution has AnalysisRun / run_id.

12. Replay means replaying persisted input_observation_ids through
    the deterministic computational path.

    Replay does NOT mean refetching the live market and expecting
    the same market prices.

13. NO REAL OUTPUT → NO SELF-GENERATED NEXT STAGE.

    AI may propose the next task, but completion of a review,
    package, dry-run, documentation artifact, or similar process
    output is never sufficient authority to automatically create
    or execute another development stage.


### Product Decisions

P1. First canonical real connector = Steam.

This is an implementation priority, not a permanent architectural
restriction. BUFF may be added later.

P2. V1 operating mode = Manual one-shot only.

user trigger
→ fetch
→ validate
→ calculate
→ persist
→ exit

No daemon.
No scheduler.
No background polling.
No automatic next run.


## Consequences

### Legacy characterization

Legacy trade-up engine and any code proposed for reuse from legacy
live_price_feed_v821.py must first pass characterization appropriate
to their own layer.

Only legacy code assets can receive a MIGRATE disposition.

The new Reconstruction Steam connector is a new implementation and
is not itself a MIGRATE object.


### Steam connector characterization

Connector-level characterization covers I/O behavior, including:

- exact item identity / market_hash_name mapping
- authenticated vs unauthenticated behavior
- response parsing
- currency interpretation
- HTTP error handling
- 429 / rate-limit behavior
- timeout / retry boundaries
- provenance capture
- freshness metadata
- secret redaction
- malformed / unexpected response fail-closed behavior


### Trade-up engine characterization

Engine-level characterization covers domain behavior, including:

- classic mode
- covert_to_gold
- probability mass approximately 1
- deterministic replay
- fee / tax boundaries
- float / wear boundaries
- StatTrak mismatch
- missing output pool
- invalid / missing price


### Freshness Human Gate

Human approval is required to:

- increase production-path max_age_seconds
- promote stale data from NON_ACTIONABLE to ACTIONABLE
- weaken default fail-closed semantics

Historical replay and research may consume stale observations without
per-run approval, but those runs remain non-actionable.


### AnalysisRun / Replay Reproducibility

Given:

- the same git_commit
- the same config_hash
- the same engine / parser / normalizer versions
- the same persisted input_observation_ids

replaying the pure computational path should produce the same
deterministic computational result.

This does not mean refetching live market data later should reproduce
the same market prices.


## Open / Deferred

- BUFF connector characterization details.
- V2 background-monitoring scheduler lifecycle design.