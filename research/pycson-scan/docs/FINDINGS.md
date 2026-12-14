# Findings

Everything below is a paper result. No trades were made. Prices are in CNY. Raw files are in
[`../results/`](../results).

## Summary

1. **Everyday "blind" contracts are real but small.** Four full-market snapshots each contained 61–71
   contracts with positive expected profit and none above ¥20.
2. **A one-year backtest agrees and shows the edge fading.** Qualifying contracts appear on most days on
   paper, concentrated in thinly traded categories, usually for a single day.
3. **The large opportunity was an event.** When a rule change made souvenir skins usable as inputs, paper
   profits were two orders of magnitude higher for a few days and then decayed.
4. **Float thresholds are priced.** A live check found listings below a trade-up threshold asking about
   1.2× the model's break-even value, with real sales at that premium.
5. **The model's valuation matches the market's.** That stable 1.2× ratio across normal and StatTrak items
   is the strongest external check on the engine.

## 1. Live snapshots: blind contracts

A blind contract uses the cheapest listings of a wear band and assumes the worst float in that band.
Each snapshot covers about 20,000 market items on three marketplaces and yields about 33,800 offers in
8 rarity groups. Outputs are valued at a realistic exit price net of fees.

| Snapshot | Contracts with positive expected profit | Profit ≥ ¥20 | Return ≥ 5% and cost ≥ ¥50 |
|---|---|---|---|
| 1 (27 Nov 2026) | 61 | 0 | 31 |
| 2 (27 Nov 2026) | 67 | 0 | 36 |
| 3 (27 Nov 2026) | 71 | 0 | 38 |
| 4 (28 Nov 2026) | 64 | 0 | 9 |

Best contract in snapshot 3: 10 × Dual Berettas | Melondrama (Battle-Scarred) at ¥25.00 gives AK-47 |
Nightwish or MP9 | Starlight Protector with equal chance. Cost ¥250, expected profit ¥15.11 (6.0%), both
outcomes profitable. Files: [`snapshot_2026-11-27/`](../results/snapshot_2026-11-27) (ranked contracts,
unit-by-unit buy list, float checklist).

## 2. Backtest over 351 days

Daily prices of 12,271 items from 3 Dec 2025 to 18 Nov 2026, one full-market solve per day under two
assumptions about how many units can be bought at the quoted price. A contract "qualifies" at profit ≥ ¥20
and return ≥ 5%. The outcome is measured with prices 10 days later (7-day trade lock plus selling time).

| | Optimistic depth | Conservative depth |
|---|---|---|
| Days with at least one qualifying contract family | 337 (96%) | 305 (87%) |
| Distinct families (same main input) | 264 | 262 |
| Episodes (runs of consecutive days) | 988 | 877 |
| Median episode length | 1 day | 1 day |
| Episodes lasting 7 days or more | 25 | 32 |
| Median paper profit 10 days later | ¥41.34 | ¥41.39 |
| Share of episodes still positive 10 days later | 80.9% | 80.8% |

By type, conservative depth: 151 normal families (median profit ¥40.89, cost ¥372.84, score 0.09),
70 StatTrak families (¥29.67, ¥407.11, 0.16), 41 souvenir families (¥64.30, ¥258.45, 0.50). The score is
expected profit divided by total standard deviation, so even the best category earns half a standard
deviation per contract.

Family-days per month, conservative depth:

| Month | Normal + StatTrak | Souvenir |
|---|---|---|
| 2025-12 | 142 | – |
| 2026-01 | 152 | – |
| 2026-02 | 59 | – |
| 2026-03 | 118 | – |
| 2026-04 | 48 | – |
| 2026-05 | 128 | 133 |
| 2026-06 | 90 | 230 |
| 2026-07 | 70 | 166 |
| 2026-08 | 38 | 85 |
| 2026-09 | 25 | 105 |
| 2026-10 | 32 | 68 |
| 2026-11 (to the 18th) | 9 | 7 |

The backtest is optimistic: one marketplace, daily closing prices, exit at the quoted ask. The live
snapshots in section 1, which use bid-aware exit prices on three marketplaces, found nothing above ¥20. Files:
[`backtest_351_days/`](../results/backtest_351_days).

## 3. The rule-change window

On 21 May 2026 a game update allowed souvenir skins as trade-up inputs. Cheap souvenir skins from old map
collections could suddenly be turned into normal-quality skins of the next rarity.

| Date (first backtest, sampled every 2 days) | Best contract, paper profit |
|---|---|
| 21 May 2026 | ¥11,967 |
| 23 May 2026 | ¥3,880 |
| 25 May 2026 | ¥759 |
| 31 May 2026 | ¥694 |
| Mid June 2026 | ¥180–450 |
| First three weeks of August 2026 | ¥45–140 |

These figures assume ten units at the quoted floor price in thin markets, so they overstate what could
have been bought. The direction is the point: the mispricing was largest on the day of the change and most
of it was gone within four days. The souvenir column in section 2 shows the tail of the same effect
(230 family-days in June, 7 in November). Souvenir packages were discontinued in the same update, so the
remaining stock is finite and is being consumed.

**A bug this exposed.** The first backtest reported profits of ¥12,000–20,000 a day for the months before
May. Those contracts used souvenir inputs before they were legal. The second backtest applies the rule from
its effective date; the typical outcome dropped from thousands of yuan to ¥41.

## 4. Listing depth

A real order book corrected an early assumption. StatTrak AUG | Fleet Flock (Field-Tested) had 33 listings:

| Price | 54.8 | 54.9 | 55.0 | 65.0 | 65.0 |
|---|---|---|---|---|---|
| Float | 0.332 | 0.251 | 0.300 | 0.372 | 0.284 |

Only three units were near the floor, so "buy ten at the lowest price" overstates profit. The solver now
treats about 10% of the listing count as available at the quote and prices the next tier at an estimated
+15%. The output marks every contract that depends on an estimated price.

## 5. Risk calibration

From 12,162 items over 180 days: drift −0.062% a day, volatility 3.15% a day. Seven-day standard deviation
by price band:

| Item price | ¥0–10 | ¥10–100 | ¥100–1,000 | above ¥1,000 |
|---|---|---|---|---|
| 7-day s.d. | 12.0% | 7.7% | 4.8% | 3.3% |

An earlier version subtracted one standard deviation from every expected value. That removed all
opportunities by construction. Volatility is now reported as risk and used in the ranking score instead.

## 6. Is float mispriced? Simulation, then a live check

**Hypothesis.** Sellers of cheap listings do not price float, so a solver that picks specific listings can
reach better output wears at floor prices.

**Scenario simulation** (not evidence). For 449 target items the cheapest listings on each marketplace were
invented: prices along a depth ladder above the real floor, floats random within the band. The solver then
chose among 13,364 synthetic listings. Counts are contract families with profit ≥ ¥20.

| Assumption about the market | Families ≥ ¥20 | Median profit |
|---|---|---|
| Blind contracts, real data | 0 | – |
| Float not priced at all | 43–54 | ¥126–149 |
| Better floats cost up to 20% more | 33 | ¥140 |
| Better floats cost up to 80% more | 24 | ¥151 |
| Better floats cost up to 200% more | 8 | ¥87 |
| Best 60% of every band already bought up | 19 | ¥39 |
| Best 90% of every band already bought up | 0 | – |
| Every seller prices each item at 1.2× its trade-up value | 34 | ¥135 |

So the layer would be worth far more than blind contracts unless good floats are either gone or priced at
their trade-up value. Only real listings can tell. File:
[`scenario_simulation.csv`](../results/scenario_simulation.csv).

**Live check, 29 Nov 2026.** For single-item contracts the model gives a float threshold and a break-even
price per input. On one marketplace the listings below each threshold were read by hand, together with the
trade history.

| Item | Float threshold | Band floor | Cheapest listing below threshold | Model break-even | Ratio |
|---|---|---|---|---|---|
| MAG-7 \| Petroglyph (Factory New) | ≤ 0.0308 | ¥8.94 | ¥16.81 | ¥13.86 | 1.21 |
| StatTrak UMP-45 \| Grand Prix (Field-Tested) | ≤ 0.2562 | ¥7.99 | ¥50.00 | ¥40.65 | 1.23 |
| StatTrak XM1014 \| Incinegator (Field-Tested) | ≤ 0.1846 | ¥34.11 | ¥144.28 | ¥117.85 | 1.22 |
| UMP-45 \| Grand Prix (Field-Tested) | ≤ 0.2562 | ¥7.12 | ¥50.00 | ¥23.51 | 2.13 |

- **The premium is paid, not just asked.** Petroglyph items with floats 0.027–0.030 sold four times that
  day at ¥19.70–19.94; one at float 0.043, above the threshold, sold at ¥9.40.
- **The threshold is a cliff.** A StatTrak Grand Prix at float 0.2502 sold for ¥29.58; one at 0.2586 sold
  for ¥8.20.
- **The same ratio three times.** The cheapest qualifying ask is 1.21–1.23× the model's break-even, for a
  cheap normal item and two StatTrak items. Sellers appear to price inputs at the contract's value before
  selling costs, which leaves a buyer at market prices about 17% short.
- **Exceptions are brief.** The ¥29.58 sale was below break-even and far below the other asks (¥50 and up).

The break-even values come from the 27 Nov snapshot; band floors moved by under 3% in between. Files:
[`live_market_check_2026-11-29/`](../results/live_market_check_2026-11-29).

**Conclusion.** The hypothesis is rejected for single-item contracts, including the StatTrak category
expected to be neglected. Two things remain open and need listing-level data at scale: contracts that mix
collections (the market prices each item on its own, the rule applies to the average), and thresholds that
no seller watches.

## 7. Ledger: do predictions hold?

Every solve writes its best contract per family to a ledger; later snapshots re-value them.

| | |
|---|---|
| Signals recorded over 4 snapshots | 56 |
| Re-valued 1–2 days later | 37 (22 families) |
| Mean predicted profit | ¥5.33 |
| Mean value at later prices | ¥6.82, all positive |
| Still enterable at the later floor prices | 38% |

Predictions were not inflated, and most opportunities were gone within two days. The sample is small and
short. File: [`ledger_report_2026-11-29.json`](../results/ledger_report_2026-11-29.json).

## 8. Performance

| Task | Before | After |
|---|---|---|
| Whole-market solve, 33,804 offers, 3 hurdle rates, one core | 114 s | 18.7 s |
| Same with 2 workers | – | 10 s |
| Solve with about 13,000 extra exact-float offers, one core | 380 s | 12.7 s |
| Solve with 92,909 exact-float offers, 2 workers | – | 40 s |
| Target list (two full solves) | 7 min | 47 s |

Measured on a 2-vCPU machine. Outputs were compared with the previous version and found identical. On a
24-thread desktop the whole post-snapshot pipeline takes about 40 seconds. File:
[`benchmarks.csv`](../results/benchmarks.csv).

## Limits

- Paper results only; no execution, slippage or failed fills.
- The backtest uses one marketplace's daily closes and exits at the ask.
- The live check is 4 items, one marketplace, one day, read by hand.
- The ledger covers two days.
- The watcher and the listing-level collectors are tested with mocked APIs and snapshot replay only.

## What this suggests

In its normal state this market is efficient at both levels examined. A tool like this earns its keep in
the days after a rule change or a new collection, when thresholds have not been priced yet, and it can map
every threshold in the market in under a minute.
