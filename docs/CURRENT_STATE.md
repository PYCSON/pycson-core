# PYCSON Reconstruction — Current State

Current milestone: Steam V1 Connector Contract (Steam Characterization Round 2 and Contract Rounds 3A–3E) — CLOSED / PASS

Validated capabilities:
- R0 Bootstrap — CLOSED
- ADR-0001 — ACCEPTED
- ADR-0002 — ACCEPTED
- Repository Governance — LOCKED
- Steam-first product decision — LOCKED
- R1 Data Contracts — CLOSED / PASS
  (canonical implementation commit: 466eb16024d23763ef2ef5476c062557a664f449)
- Steam connector implementation — NOT STARTED
- BUFF integration — NOT STARTED
- Persistence — NOT STARTED
- EV migration — NOT STARTED
- Scheduler / background polling — OUT OF V1

Current blocker: None

Next human-approved task: Complete Documentation Gate 2 verification of the
landed Steam V1 connector contract (docs/steam/steam-v1-connector-contract.md
and the "Steam V1 Connector" section below), then approve commit and push.
Steam connector implementation remains NOT STARTED and is not authorized by
this documentation step; a separate Steam V1 implementation specification
must be reviewed and approved before connector implementation is authorized.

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

- Steam V1 connector implementation: NOT STARTED
- Steam normalization implementation: NOT STARTED
- normalization diagnostics persistence: NOT STARTED
- Repository persistence implementation for this connector: NOT STARTED
- EV integration from the canonical Steam connector: NOT STARTED
- scheduler/background polling: OUT OF V1

No implementation, test-pass, real-run, or production-readiness claim is made by
the completion of the design contract.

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

Persist the reviewed Round 2 / Round 3 Steam V1 contract into the canonical
repository and update this CURRENT_STATE entry.

This documentation step does NOT include Steam connector implementation.

After the documentation diff is independently reviewed and accepted:

1. commit and push the documentation/state update;
2. prepare a separate Steam V1 implementation specification;
3. only then authorize connector implementation.

### Reconstruction Anchor

No reconstruction Anchor has been triggered yet.

Design-contract completion alone does not satisfy the Anchor trigger.
