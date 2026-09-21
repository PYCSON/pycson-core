# ADR-0002: Repository, Runtime, Evidence, and Archive Boundaries

- Status: Accepted
- Date: 2026-09-20
- Supersedes: None
- Related: ADR-0001 (Canonical Rebuild Round 1 Foundations)

## Context

PYCSON Reconstruction closed R0 (canonical repository bootstrap) at commit
`70ab79fd4eafdeec7df7e3110d938c4bbb3d1f73`. Before any R1 implementation
work begins, the project needs an explicit decision about where different
kinds of history and evidence live.

The legacy PYCSON project accumulated multiple, overlapping systems that
all tried to answer "what happened and why": a `words.cossp` narrative
log, numbered stages, per-work handoff/review packages, a separate
`pycson-footprints` Git repository, and large ad-hoc backups. These
systems duplicated each other's responsibility for recording history,
and it eventually became unclear which one held the truth for any given
question. This ADR exists to prevent the Reconstruction from recreating
that pattern.

## Decision

### 1. Canonical source repository

`PYCSON_RECONSTRUCTION\pycson-core` is the single canonical implementation
repository. All new source code, tests, and ADRs are authored here.

### 2. Legacy footprints repository

The existing `pycson\00_GITHUB_FOOTPRINTS\pycson-footprints` repository is
frozen as legacy historical evidence, read-only. It does not receive new
Reconstruction commits, does not become a Git remote of `pycson-core`, and
its history is not merged into the new Git lineage. Future documents may
reference it (e.g., by recording its legacy local HEAD) but must not copy
it.

### 3. No second footprint system

The Reconstruction does not create a `pycson-footprints-v2` or any
equivalent system. History responsibility is split by kind, each with
exactly one primary source of truth:

| Question | Primary source of truth |
|---|---|
| How did the code change over time? | Git commit history |
| Why was an architectural decision made? | ADR |
| What did a specific real run observe or produce? | AnalysisRun / Observation / structured runtime DB |
| What is the system's current state? | `docs/CURRENT_STATE.md` |
| How do we recover from data loss? | Anchor snapshot |
| What happened in legacy PYCSON? | Baseline v1.1 + frozen legacy tree + old footprints |

### 4. GitHub / publication boundary

A canonical GitHub remote for `pycson-core` may be created now, and
defaults to **private**. Creating it, or pushing to it while private, is a
normal engineering action.

The following are **Human Gate** actions and must never be performed
autonomously by either AI:
- changing the remote from private to public,
- creating any public mirror,
- publishing a GitHub Release,
- publishing a Gist containing implementation code,
- any public technical blog post or GitHub Pages content describing
  implementation details.

Until the patent strategy for PYCSON is explicitly resolved (abandoned, or
an application filed), the project does not create voluntary public
disclosures. This is a governance boundary, not legal advice; an actual
patent filing decision requires a qualified patent professional or
institutional tech-transfer review.

### 5. Source / runtime physical separation

Source code and runtime state are physically separate directory trees,
not parent/child:

```text
Desktop\
├─ pycson\                         # frozen legacy (read-only)
├─ PYCSON_MISC\                    # historical archive / A0
├─ PYCSON_RECONSTRUCTION\
│  └─ pycson-core\                 # canonical Git source
└─ PYCSON_RUNTIME\                 # runtime state, not Git-tracked
   ├─ db\
   ├─ observations\
   ├─ raw\
   ├─ cache\
   └─ logs\
```

Nothing under `PYCSON_RUNTIME\` is committed to `pycson-core`, even via
`.gitignore`; the separation is physical, not merely a git-ignore rule.
Secrets do not live under `PYCSON_RUNTIME\` either — see the raw payload
rule below.

Any raw response payload that is persisted under `PYCSON_RUNTIME\raw\`
must have completed secret redaction before it is written to that
persistence layer. This does not mean a connector may never hold an
unredacted response in ephemeral memory while processing it — it means no
unredacted payload is ever written to disk, database, log, or any other
persisted location.

### 6. Just-in-time file and directory creation

A canonical file or directory is created only when a real, long-lived
asset is ready to occupy it — never in anticipation of future use. "This
might be useful later" is not sufficient justification to create a
canonical file.

Directories already established by ADR-0001 (`connectors/`,
`observations/`, `repository/`, `engine/`, `cli/`, each with a package
initializer) remain, because they are current architecture boundaries
with real occupants, not speculative scaffolding.

The following are explicitly **not** created yet, and are created only
when their first real asset exists: `connectors/buff/`, `engine/combo/`,
`engine/risk/`, `decision/`, `orchestration/`, `docs/legacy/`,
`docs/architecture/`.

### 7. `CURRENT_STATE.md`

There is exactly one current-state document: `docs/CURRENT_STATE.md`. It
records state, not narrative.

It is updated only on:
- closure of an R-numbered milestone,
- a Human Gate decision,
- a material blocker or canonical state transition.

It is **not** updated on every commit, and never records: AI debate
process, chat summaries, review history, or a commit-by-commit changelog.

It also does not record the current Git HEAD commit hash — a file cannot
reliably record the commit that contains itself. `git rev-parse HEAD`
answers that question; `CURRENT_STATE.md` records milestone, validated
capabilities, current blocker, next human-approved task, and the latest
relevant Anchor/milestone.

### 8. ADR boundary

An ADR is created only for a decision with long-term implementation
consequences, where a future engineer could reasonably ask "why was this
designed this way." Examples that warrant an ADR: why runtime and source
are physically separated, why Observation is modeled a particular way,
why a persistence strategy was chosen, why a long-term security boundary
was introduced.

Examples that do **not** warrant an ADR: fixing a regex, installing
pytest, a single HTTP 429, a test failing on a given day. These belong in
commit messages, issues, or runtime audit records.

An AI debate transcript is never itself a project asset, regardless of
length or effort spent.

### 9. Anchor numbering and trigger

Legacy `A0` retains its unique historical meaning and is not reused.
Reconstruction milestones begin at `A1` and continue `A2`, `A3`, ... .

`A1` is provisionally triggered by: the first successful canonical closed
loop — real Steam data → Observation → validation → EV → decision — with
corresponding code, tests, and runtime evidence all present. R0, R1, R2,
and other infrastructure-only milestones do not themselves trigger an
Anchor.

When the first Reconstruction Anchor is actually needed, it is created
under `PYCSON_MISC\RECONSTRUCTION_ANCHORS\`, not created in advance.

### 10. Five-layer evidence model

Any dispute about "does the system actually do X" is resolved by
consulting the layer of evidence that answers that question, not by
searching chat history:

```text
ARCHITECTURE TRUTH   → ADR
IMPLEMENTATION TRUTH  → source + tests
EXECUTION TRUTH        → AnalysisRun / Observation / runtime DB
CHANGE TRUTH            → Git commit history
RECOVERY TRUTH          → Anchor snapshots
```

Legacy PYCSON facts are a separate, sixth category — **HISTORICAL
TRUTH** — answered by Baseline v1.1, the frozen legacy tree, and the old
footprints repository. It is not merged into the five layers above,
because it describes a system this project no longer extends.

### 11. Raw payload retention

No fixed TTL is set for raw payloads at this time. Raw payload:
- must have secret redaction completed before it is persisted (see
  Section 5),
- is not deleted automatically "because time passed",
- has its retention policy designed later, once real data volume and
  usage patterns exist,
- may be garbage-collected in the future only in a way that does not
  break Observation integrity, provenance identity, or audit
  requirements.

`AnalysisRun` replay does not depend on raw payload. Replay depends only
on persisted `input_observation_ids`, the same code version, the same
config, and the same engine version, reproducing the same result. Raw
payload is source/parsing audit evidence, not a required input to
deterministic engine replay.

If a raw payload is deleted under a future retention policy, at minimum a
tombstone record is kept: `raw_payload_id`, `content_hash`, `source`,
`observed_at`, `parser_version`, `retention_state`.

### 12. Private remote timing

A private canonical GitHub remote for `pycson-core` may be created now; it
does not need to wait for R1, a Steam connector, or A1. Before the first
push, the following must be confirmed: the remote points at the new
`pycson-core` repository (not the legacy footprints repository),
repository visibility is private, no legacy tree has been accidentally
included, and the secret-scan pre-commit hook is still active. Creating
this remote is a post-R0 repository operation and does not reopen R0,
which remains closed.

## Consequences

- Legacy PYCSON's history systems (`words.cossp`-style narrative log,
  numbered stages, handoff packages, footprints repo, ad-hoc backups)
  stop being extended. They remain readable as historical evidence only.
- Every future "where does this file go" question has exactly one answer,
  determined by the table in Section 3 and the JIT rule in Section 6.
- Publishing anything about PYCSON outside the private canonical
  repository requires an explicit, separate human decision; no AI in this
  project may cross that boundary autonomously.
- R1 implementation may begin only after this ADR and
  `docs/CURRENT_STATE.md` exist as committed, canonical-recording-status
  assets in `pycson-core` — a governance decision that is only agreed in
  conversation is not yet canonical. (R1 design/discussion is already
  underway; only R1 implementation code is gated by this commit.)