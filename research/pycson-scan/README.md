# pycson-scan

[![tests](https://github.com/PYCSON/pycson-core/actions/workflows/research-pycson-scan.yml/badge.svg)](https://github.com/PYCSON/pycson-core/actions/workflows/research-pycson-scan.yml)

**An optimiser, backtester and monitor for CS2 "trade-up contracts", built to answer one question with data:
is there repeatable profit in them, or is the market already efficient?**

A trade-up contract swaps 10 skins of one rarity for 1 random skin of the next rarity. Which 10 you pick
decides the odds, the wear of the result and the cost. This project prices about 20,000 market items across
three marketplaces, finds the best contract in the whole market exactly, and checks its own answers against
a year of history and against live listings.

> Status: research prototype, work in progress. Paper results only. **No trades were made and nothing here
> is financial advice.** The answer so far is mostly "the market is efficient" (see [Findings](#findings)).

## At a glance

| | |
|---|---|
| Problem size | 16,877 skin / wear / quality combinations from 93 collections, quoted on 3 marketplaces |
| Core algorithm | Contract selection reformulated as a bounded knapsack and solved exactly |
| Speed | Whole-market solve 114 s → 18.7 s on one core (33,804 offers) with identical output |
| Validation | 89 automated tests, including equivalence with brute force; 351-day backtest; live-market check |
| Code | About 5,200 lines of Python in 21 modules + 1,500 lines of tests. Standard library only (one optional module uses NumPy) |
| Result | Everyday edges are small (under ¥20 a contract, 5–8% return); float thresholds are already priced at about 1.2× the model's value; the one large opportunity was a short window after a rule change |

![Live board](docs/board.png)

*The monitoring board, rendered by replaying the stored 27 Nov 2026 snapshot through the watcher
(interface in Chinese: signal grade, main input, expected profit, cost, return, score, win probability,
worst case, age, inputs and outputs).*

## How it works

```mermaid
flowchart LR
    A[Price API<br/>3 marketplaces] -->|resumable collector<br/>1 request / minute| B[(Snapshot<br/>~20,000 items)]
    C[Skin catalogue<br/>float ranges, collections] --> D
    B --> D[Rules engine<br/>float formula, odds]
    D --> E[Global solver<br/>knapsack per rarity]
    H[1 year of daily prices] --> F[Risk model] --> E
    E --> G[Ranked contracts<br/>+ unit-by-unit buy list]
    E --> I[Backtest<br/>351 days]
    E --> J[Watcher + board<br/>changes only]
    G --> K[Paper ledger<br/>predicted vs. later prices]
```

1. **Collect.** A resumable collector pulls lowest asks, bids and listing counts under a one-request-per-minute
   limit (a full snapshot takes 3.5–5 hours), with retries, a disk guard and a clean stop on a rejected key.
2. **Model the rules.** Each input's float is normalised to its skin's range; the average decides the float of
   the output; the chance of each output follows the share of inputs from its collection.
3. **Solve.** Profit splits into a sum over inputs, coupled only by the average-float budget. So for each
   candidate average there is one bounded knapsack over every offer of that rarity. It is solved exactly with
   dynamic programming after three exact pruning steps. Details: [docs/ALGORITHM.md](docs/ALGORITHM.md).
4. **Price risk.** Volatility and drift over the 7-day trade lock are calibrated on 12,162 items × 180 days.
   Contracts are ranked by expected profit ÷ total standard deviation (output lottery + price risk).
5. **Check.** Every signal goes into a ledger and is re-valued against later snapshots. A backtest replays
   351 days. A checklist turns the model's float thresholds into questions that can be answered on a live market.

## Findings

Full write-up with tables and raw files: [docs/FINDINGS.md](docs/FINDINGS.md). Data: [`results/`](results).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/opportunities_per_day_dark.svg">
  <img alt="Daily count of contract families that cleared the profit hurdle in a one-year backtest. The 7-day average jumps to about 18 a day after a rule change on 21 May 2026 and falls to under one a day by November." src="docs/opportunities_per_day_light.svg">
</picture>

*Drawn from [`results/backtest_351_days/by_day.csv`](results/backtest_351_days/by_day.csv) by
`python3 -m pycson_scan.figures`.*

| Question | What the data says |
|---|---|
| Do profitable "blind" contracts exist (any float in a wear band)? | On paper, yes: on 87–96% of 351 backtested days at least one cleared ¥20 and 5%, fading to under one a day by November 2026. With realistic exit prices, 4 live snapshots found 61–71 positive contracts each and none above ¥20 |
| Do predictions hold? | 37 recorded signals re-valued 1–2 days later: predicted mean ¥5.33, later value ¥6.82, all still positive; only 38% could still be entered at the new prices |
| When is the market *not* efficient? | Right after a rule change. On 21 May 2026 souvenir skins became usable as inputs; the best paper contract fell from about ¥12,000 to ¥759 within four days |
| Are float thresholds (the classic trick) mispriced? | No. On live listings the cheapest qualifying item asks 1.21–1.23× the model's break-even value in 3 of 4 items checked, and recorded sales confirm the premium is paid. An item 0.0024 above a threshold sold at the floor price |
| Does the model agree with professional sellers? | Yes: that stable 1.2× ratio means the valuation matches how the fodder market is priced |

A negative result, measured rather than assumed, is the main output so far.

## Verifying AI-generated code

This project was built with AI-assisted development (see [How this was built](#how-this-was-built)), so
most of the engineering effort went into proving the code right:

- **Equivalence tests.** The fast solver is compared with brute-force enumeration and with the unpruned
  dynamic programme on random instances; the 6–30× speed-up had to leave every result unchanged.
- **Mocked APIs.** Collectors, the watcher and the listing fetcher are tested against fake HTTP servers:
  paging, resume after interruption, rejected keys, rate-limit stops, both documented reply shapes.
- **Replay at real scale.** The watcher was run against a stored 16,877-name snapshot with an injected
  price change, which it reported in the next round.
- **Catching a wrong result.** The first backtest showed large profits before May 2026. They came from
  contracts that were not legal before the rule change; the backtest was rewritten and the numbers dropped
  by two orders of magnitude.
- **Checking assumptions against the market.** A real order book showed only 3 of 33 listings near the
  floor price, so "ten units at the lowest price" was replaced by a depth ladder. The float hypothesis was
  tested on live listings and rejected.
- **Testing the write-up.** `tests/test_results_consistency.py` recomputes the headline numbers of this
  README from the files in `results/` and regenerates the figure, so the text and the picture cannot drift
  away from the data.
- **A second implementation.** The core pipeline's exact engine (`src/pycson/engine/tradeup.py`) is
  compared with this prototype's floating-point reference model on 300 random contracts.

## Snapshot integrity

Each item and platform gets its ask, bid and counts from the same newest recorded batch
(`fetched_at` in Unix seconds). Explicit zero stock removes the old quote. A missing
market or failed batch is not a delisting. Conflicting observations with the same timestamp
are excluded until a newer observation is available. Undated legacy batches are a fallback,
with the old input order used only between undated batches. Collection time alone cannot
prove how recently a platform updated a particular price.

Resume only with the original ordered list. A different universe, misnumbered file, failed
cached response or wrong batch membership requires a clean output directory.
The watcher labels replay-only rounds and failed refreshes, including empty responses.
These rounds do not emit signal events or write to the paper ledger. Prices from other
batches may still appear on the board. No live execution is performed.

## Listing identity

The solver and fodder table count each `c5#ID` or `csfloat#ID` once, including overlapping
pages, multiple snapshots and combined CSV + directory inputs. Missing collector IDs are skipped
with a warning. If a repeated ID disagrees on skin, variant, float or price, the run stops with
the conflicting ID. Select one consistent snapshot or regenerate an old, rounded CSV with
`listings export` before retrying. Other CSV source labels are free text and count as separate
units. Band-level estimates are still estimates and do not establish distinct physical inventory.

## Layout of this folder

| Path | Contents |
|---|---|
| `pycson_scan/solver.py` | Global optimiser: pruning, Lagrangian bound, reduced-cost fixing, exact DP |
| `pycson_scan/engine.py`, `catalog.py`, `prices.py` | Trade-up rules, skin catalogue, price book |
| `pycson_scan/steamdt.py`, `listings.py` | Price and listing collectors (resumable, read-only) |
| `pycson_scan/backtest.py`, `calibrate.py` | 351-day backtest, risk calibration |
| `pycson_scan/solve.py`, `targets.py`, `fodder.py`, `predict.py` | Nightly solve with user filters, float checklist, fodder price table, exact prediction of one contract |
| `pycson_scan/ledger.py`, `watch.py` | Paper-trade ledger, round-the-clock watcher and HTML board |
| `pycson_scan/figures.py` | Draws the figure above from the result files |
| `tests/` | 106 tests (pytest) |
| `results/` | Backtest output, a solved snapshot, the live market check, scenario simulation, benchmarks |
| `docs/` | [Algorithm](docs/ALGORITHM.md), [findings](docs/FINDINGS.md), [version history in Chinese](docs/CHANGELOG.zh.md) |
| `scripts/` | Shell wrappers for long, resumable runs |
| `data/` | Skin catalogue (third party, MIT, see below) and Chinese item names |

## Running it

```bash
python3 -m pip install -r requirements-dev.txt     # pytest, numpy
python3 -m pytest -q tests                         # 106 tests, about a minute, no network

# Predict one contract exactly (10 inputs as "name:float"); needs no price data
python3 -m pycson_scan.predict "UMP-45 | Grand Prix:0.2510" "UMP-45 | Grand Prix:0.2530" \
  "UMP-45 | Grand Prix:0.2540" "UMP-45 | Grand Prix:0.2550" "UMP-45 | Grand Prix:0.2560" \
  "UMP-45 | Grand Prix:0.2520" "UMP-45 | Grand Prix:0.2535" "UMP-45 | Grand Prix:0.2545" \
  "UMP-45 | Grand Prix:0.2555" "UMP-45 | Grand Prix:0.2505"
```

Solving a live market needs your own API key for the price source and a collected snapshot
(`python3 -m pycson_scan.steamdt collect ...`, then `scripts/after.sh`). No market data is shipped here
apart from the derived result files in `results/`.

## Status and limits

- Works and tested: collector, rules engine, solver, risk model, backtest, ledger, checklist, prediction.
- Prototype: the watcher and the listing-level collectors are tested with mocked APIs and snapshot replay;
  they have not been validated against the live services.
- The backtest is optimistic: one marketplace, exit at the quoted ask, daily closes.
- The live float check covers 4 items on one marketplace on one day.
- Read-only by design: no marketplace accounts are automated and there is no buying or selling code.

## How this was built

Built with AI-assisted development: an AI coding assistant (Claude) wrote most of the code in this folder
under my direction. My part: the problem and the domain rules, the requirements (real-time graded signals, user filters,
cross-market comparison), running every collection, backtest and long job on my own machine, reading real
order books to correct the model (listing depth, the importance of per-listing float), and the manual
live-market check. The project began in September 2025; this folder holds the scanner and optimiser
line written in late November 2026. It is a research prototype, kept separate from the stricter,
production-style rebuild in the rest of this repository (see the [root README](../../README.md)).

## 中文简介

PYCSON 扫描器：针对 CS2 "炼金合同" 的全市场期望值优化、回测与监控。把"选哪 10 件材料"化成带平均磨损约束的
背包问题并精确求解（全市场 33,804 个报价，单核 114 秒降到 18.7 秒，结果逐字节相同）；用一年日线回测 351 天，
并在真实挂单上核对。结论以否定为主：日常机会很小（每单不到 ¥20），磨损门槛已被市场按模型保本价的约 1.2 倍定价，
较大的机会只出现在规则变更后的几天。研究原型，仅纸面结果，没有做过真实交易。逐版本说明见
[docs/CHANGELOG.zh.md](docs/CHANGELOG.zh.md)。

## Credits and licence

- Skin catalogue: [ByMykel/CSGO-API](https://github.com/ByMykel/CSGO-API), MIT licence
  (`data/BYMYKEL_LICENSE.txt`).
- Market prices: SteamDT aggregator API, used with the owner's key within its documented rate limit.
- No open-source licence is granted for the code in this folder. All rights reserved.
