# PYCSON Reconstruction — Current State

Current milestone: R1 Data Contracts — CLOSED / PASS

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

Next human-approved task: Characterize the Steam V1 connector boundary and
source behavior (endpoint semantics, minimal request parameters, request
identity allowlist, authenticated vs anonymous behavior differences, HTTP
success vs semantic success detection, raw price/volume formats, currency
mapping, source_item_name definition, QuoteObservation construction
conditions, fail-closed conditions, and persistence/redaction boundaries)
before implementing any Steam HTTP integration.

Latest relevant Anchor: Legacy A0 remains the historical baseline. No
Reconstruction Anchor exists yet.