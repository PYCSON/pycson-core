# PYCSON Core

> **Status: work in progress.** Personal project, under active development.

PYCSON is a Python data pipeline for the CS2 (Counter-Strike 2) skin market.
The long-term goal is a decision-support tool. It fetches market prices,
validates and normalises them, and calculates the expected value (EV) of
trade-up contracts.

This repository is a clean rebuild of an earlier prototype. The rebuild is
contract-first: each data source gets a written contract and specification
before any code. Nothing moves to the next stage until the current one has
passing tests.

## Research prototype and results (November 2026)

[![research tests](https://github.com/PYCSON/pycson-core/actions/workflows/research-pycson-scan.yml/badge.svg)](https://github.com/PYCSON/pycson-core/actions/workflows/research-pycson-scan.yml)

[`research/pycson-scan/`](research/pycson-scan) holds the most recent work in this project: a whole-market
optimiser, backtester and monitor for CS2 trade-up contracts. It is a research prototype (paper results only,
no trades were made), kept separate from the stricter rebuild in the rest of this repository.

![Monitoring board](research/pycson-scan/docs/board.png)

| | |
|---|---|
| Scale | 16,877 skin / wear / quality combinations on 3 marketplaces; 351-day backtest |
| Algorithm | Contract selection as a bounded knapsack, solved exactly. Whole-market solve 114 s → 18.7 s on one core with identical output |
| Validation | 79 automated tests, including equivalence with brute force; a manual check against live listings |
| Result | Mostly negative: everyday edges are under ¥20 a contract, and float thresholds are already priced at about 1.2× the model's value |

More: [overview](research/pycson-scan/README.md) · [findings](research/pycson-scan/docs/FINDINGS.md) ·
[algorithm](research/pycson-scan/docs/ALGORITHM.md) · [result files](research/pycson-scan/results)

## What works today

**Steam Community Market price connector** (`src/pycson/connectors/steam/`)

- Fetches one item's `priceoverview` quote (lowest price, median price, volume)
  for CS2 (`appid 730`) in USD, EUR or CNY.
- Parses prices and volumes strictly. Each currency has an exact format, and
  malformed values are rejected rather than guessed.
- Never raises on bad data. It returns a typed success or failure result that
  records the failure stage and reason (HTTP error, bad content type, invalid
  JSON, currency mismatch, and so on).
- Records provenance for every observation: when it was fetched, which
  parser and normaliser version handled it, and a request-identity hash.
- Uses anonymous requests only. No cookies, tokens or credentials are sent or
  stored.

**Typed data contracts** (`src/pycson/contracts.py`)

- Immutable dataclasses for item identity, quote and market-depth
  observations, provenance and freshness checks.
- Validation is built into the constructors (UTC-aware timestamps,
  non-negative prices and volumes, currency codes).

**Engineering practices**

- 81 tests (plus 142 subtests), run with `pytest`
- Standard library only at runtime (no third-party dependencies)
- A pre-commit hook runs a secret scanner (`scripts/secret_scan.py`) so that
  credentials cannot enter Git history
- Architecture decisions are recorded as ADRs in `docs/adr/`

## Roadmap

- [x] Data contracts
- [x] Steam price connector
- [ ] Local persistence of observations
- [ ] Second market source (BUFF)
- [ ] Trade-up expected-value engine
- [ ] Simple command-line interface

V1 runs one shot at a time. The user triggers a run, and it fetches,
validates, calculates, saves and exits. There is no background polling and
no automated trading.

## Run the tests

Requires Python 3.12+.

```bash
pip install -e ".[dev]"
pytest
```

## How it was built

AI-assisted development. AI tools were used to draft specifications and
generate code. I review and test every change, and a change is only accepted
once its behaviour is verified against the written contract and the test
suite.

## Repository layout

```
src/pycson/            package source
  contracts.py         typed data contracts
  connectors/steam/    Steam price connector
tests/                 test suite
docs/                  current state, ADRs, Steam contract and spec
scripts/secret_scan.py pre-commit secret scanner
```

See `docs/CURRENT_STATE.md` for detailed milestone status and
`SECURITY.md` for the secret-handling rules.
