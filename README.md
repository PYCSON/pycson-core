# PYCSON Core

[![tests](https://github.com/PYCSON/pycson-core/actions/workflows/tests.yml/badge.svg)](https://github.com/PYCSON/pycson-core/actions/workflows/tests.yml)
[![research tests](https://github.com/PYCSON/pycson-core/actions/workflows/research-pycson-scan.yml/badge.svg)](https://github.com/PYCSON/pycson-core/actions/workflows/research-pycson-scan.yml)

> **Status: work in progress.** Personal project, under active development. Paper results only: no trades
> were made and nothing here is financial advice.

PYCSON is a Python data pipeline and research toolkit for the CS2 (Counter-Strike 2) skin market. It asks one
question and answers it with data: can "trade-up contracts" (ten skins in, one random skin out) be priced well
enough to find repeatable profit, or is the market already efficient?

## December research update · PYCSON 3.8

[Market lab and offline reproduction](research/pycson30/README.md) · [Findings](research/pycson30/milestones/2026-12-23-pycson-3.8/README.md) · [Version history](research/pycson30/HISTORY.md)

In one order-level sample, removing a scarce input left a platform balance estimate of +$5.28. After re-optimising with the illustrative funding and exit costs, the best estimate was −$3.04. Four short public-market panels also failed the net hurdle. These observations do not establish long-run returns.

## Project components

- **Core pipeline** ([`src/pycson`](src/pycson)): a strict, contract-first rebuild. A typed Steam price
  connector feeds validated observations into an append-only SQLite store; an exact expected-value engine
  reads them back; every run is recorded so it can be replayed.
- **Research prototype** ([`research/pycson-scan`](research/pycson-scan)): a whole-market optimiser, a
  351-day backtest and a check against live listings. The historical results below come from this prototype.
- **Order-level market lab** ([`research/pycson30`](research/pycson30/README.md)) examines replacement materials, bid depth and cost sensitivity. It has its own offline tests.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="research/pycson-scan/docs/opportunities_per_day_dark.svg">
  <img alt="Daily count of contract families that cleared the profit hurdle in a one-year backtest. The 7-day average jumps to about 18 a day after a rule change on 21 May 2026 and falls to under one a day by November." src="research/pycson-scan/docs/opportunities_per_day_light.svg">
</picture>

*Paper opportunities jumped when a game update changed the rules, then faded within months: the market
corrects. Data: [`by_day.csv`](research/pycson-scan/results/backtest_351_days/by_day.csv); drawn by
[`figures.py`](research/pycson-scan/pycson_scan/figures.py), and a test regenerates the picture from the data.*

## Results at a glance

| | |
|---|---|
| Scale | 16,877 skin / wear / quality combinations on 3 marketplaces; 351-day backtest |
| Algorithm | Contract selection as a bounded knapsack, solved exactly. Whole-market solve 114 s → 18.7 s on one core with identical output |
| Validation | 180 core tests and 106 research tests, run on every push. The fast solver is checked against brute force, the two engines against each other, and the numbers in this README against the shipped result files |
| Result | Mostly negative: everyday edges are under ¥20 a contract, and float thresholds are already priced at about 1.2× the model's value. The one large opportunity was a short window after a rule change |

More: [research overview](research/pycson-scan/README.md) · [findings](research/pycson-scan/docs/FINDINGS.md) ·
[algorithm](research/pycson-scan/docs/ALGORITHM.md) · [result files](research/pycson-scan/results)

## Try it in 30 seconds

No API key and no network. Requires Python 3.12+.

```bash
pip install -e .
pycson-demo            # or: python -m pycson.cli.demo
```

The demo runs the whole core pipeline once and exits: fetch and validate, persist, read back with SQL,
check freshness, calculate, record the run, replay it from the database.

```text
1. Fetch and validate (Steam priceoverview connector, anonymous, CNY)
   OK    AWP | Pink DDPAT (Field-Tested)    lowest CNY 46.50   median CNY 47.10   volume 132
   FAIL  AK-47 | Redline (Field-Tested)     RESPONSE_NORMALIZATION_FAILURE / PRICE_PARSE_ERROR
2. Persist (SQLite, append-only; observation and diagnostics in one transaction)
3. Read back with SQL (newest quote per item) and check freshness (max age 15 min)
4. Expected value of the example contract (exact arithmetic, seller fee 15.0%)
   cost CNY 33.50 | expected proceeds CNY 35.84 | expected profit CNY 2.34
5. Record the run, then replay it from the stored observations
   replay from the database: identical result
```

Replies in the demo are bundled sample responses, not market data, so its money figures are illustrative.
`pycson-demo --age-hours 24` shows stale quotes stopping the run instead of being used.

## What is in the core pipeline

**Steam price connector** ([`connectors/steam`](src/pycson/connectors/steam))

- Fetches one item's `priceoverview` quote for CS2 in USD, EUR or CNY. Anonymous requests only: no cookies,
  tokens or credentials are sent or stored.
- Parses prices and volumes with an exact grammar per currency. Malformed values are rejected, not guessed.
- Never raises on bad data. It returns a typed success or a classified failure (stage and reason).

**Typed data contracts** ([`contracts.py`](src/pycson/contracts.py))

- Immutable dataclasses for item identity, observations, provenance, freshness and run records.
- Money is `Decimal`, a missing value is `None` and never 0, timestamps must be timezone-aware UTC.

**SQLite evidence store** ([`repository/sqlite_store.py`](src/pycson/repository/sqlite_store.py))

- An observation and its parsing diagnostics are written in one transaction; failures are stored too.
- Append-only, enforced inside the database: triggers reject every `UPDATE` and `DELETE`.
- Exact round trip: money as decimal text, volumes of any size, UTC timestamps that sort as text.
- A run can only reference observations that are stored (foreign keys), which is what makes replay possible.

```sql
-- The newest quote per item, as the store's latest_quotes view defines it
SELECT observation_id, canonical_item_key, currency, observed_at, lowest_listing_price
FROM (
    SELECT q.*,
           ROW_NUMBER() OVER (
               PARTITION BY source, canonical_item_key, currency
               ORDER BY observed_at DESC, observation_seq DESC
           ) AS recency_rank
    FROM quote_observations AS q
)
WHERE recency_rank = 1;
```

**Trade-up engine** ([`engine/tradeup.py`](src/pycson/engine/tradeup.py))

- Expected value of one ten-input contract under the current game rules, in exact rational arithmetic.
- A missing price makes the result incomplete; it is never treated as zero.
- Cross-checked on 300 random contracts against the research prototype's separate floating-point model.

## Engineering practices

- Standard library only at runtime. The development extra installs `pytest` and Playwright for the [offline Chrome check](research/pycson30/audits/youpin/Joint/README.md).
- CI runs the secret scanner, the core tests and the demo on Python 3.12 and 3.13, and the research
  tests on Python 3.13.
- A pre-commit hook runs the secret scanner (`scripts/secret_scan.py`) so credentials cannot enter Git history.
- Architecture decisions are recorded as short ADRs in [`docs/adr`](docs/adr); the Steam connector was
  written against a contract and a specification in [`docs/steam`](docs/steam).
- Runtime data never lives in the source tree: the demo refuses a database path inside the repository.

## Roadmap

- [x] Data contracts
- [x] Steam price connector
- [x] Local persistence of observations (SQLite)
- [x] Trade-up expected-value engine (ten-input contracts)
- [x] One-shot command-line demo (offline)
- [ ] Recorded live run of the connector
- [ ] Second market source
- [ ] Bring the research optimiser into the core pipeline

V1 runs one shot at a time. The user triggers a run, and it fetches, validates, persists, calculates and
exits. There is no background polling and no automated trading.

## Run the tests

```bash
pip install -e ".[dev]"
pytest                                             # core: 180 tests, including offline Chrome when installed
cd research/pycson-scan
pip install -r requirements-dev.txt
python -m pytest -q                                # research: 106 tests, about a minute
```

## How it was built

AI-assisted development. AI coding assistants drafted the specifications and wrote most of the code, under my
direction. My part: the problem and the domain rules, the requirements and priorities, the decisions on what
to accept, running the data collection and the long jobs on my own machine, and checking the model's
assumptions against the real market by hand.

How the code was checked differs by part, and it is stated here as it happened. The data contracts and the
Steam connector were reviewed by a second AI model against the written contract before they were accepted.
The SQLite store, the engine and the demo were added later in one step; their checks are the test suite, the
cross-check against the research model, and CI. The research prototype is checked by its own tests, by
replaying real snapshots, and by one manual check against live listings.

## Repository layout

```
src/pycson/
  contracts.py              typed data contracts
  connectors/steam/         Steam price connector
  repository/sqlite_store.py  append-only SQLite evidence store
  engine/tradeup.py         exact trade-up expected value
  cli/demo.py               offline one-shot demo
tests/                      core test suite
research/pycson-scan/       research prototype: optimiser, backtest, results
research/pycson30/          read-only market experiments, tests and archive
docs/                       current state, ADRs, Steam contract and spec
scripts/secret_scan.py      pre-commit secret scanner
```

See [`docs/CURRENT_STATE.md`](docs/CURRENT_STATE.md) for milestone status and [`SECURITY.md`](SECURITY.md)
for the secret-handling rules. No open-source licence is granted; all rights reserved.
