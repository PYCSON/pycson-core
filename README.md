# PYCSON Core

Canonical reconstruction repository for PYCSON.

## Status

- Historical Audit: CLOSED
- Baseline v1.1: FROZEN
- A0: CLOSED
- Pre-Debate Gate: COMPLETE
- ADR-0001: ACCEPTED
- Architecture Round 1: CLOSED
- Current engineering phase: R0 Bootstrap

## Repository Boundary

This repository is the new canonical implementation workspace.

The historical PYCSON tree is a frozen evidence/source pool and must not
be edited as part of normal Reconstruction development.

Legacy code is never migrated merely because it exists or previously ran.
Characterization precedes any MIGRATE decision.

## V1 Operating Mode

Manual one-shot only:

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

## Governance

NO REAL OUTPUT → NO SELF-GENERATED NEXT STAGE.

AI discussion itself is not a project artifact.
Only accepted architecture decisions become bounded ADRs.