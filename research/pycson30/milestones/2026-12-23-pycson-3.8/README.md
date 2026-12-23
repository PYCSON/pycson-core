# PYCSON 3.8 · What survives the disappearance of a cheap input?

23 December 2026 · [Previous study](../2026-12-23-pycson-3.7.1/README.md) · [Offline study](../../reports/PYCSON_38.html) · [Reproduce](../../README.md)

**Decision.** Keep observing. Removing one particular input left a positive balance estimate in one order-level sample, but none of the tested routes cleared the funding and withdrawal model. A positive mean can coexist with a high probability of loss.

## Order-level sample

One ordinary Classified observation contained 1,793 input candidates and 24 output names. Of the 228 retained orders, 212 had no public buyer identity. An anonymous order can quote a price. It does not establish independent demand. Nine of ten original inputs were still visible, including the pivot. The other missing item was a different copy of the same skin. Replacing that slot while retaining the other nine gave +5.259 in platform units and −2.277 under the 3.7 exit scenario.

Amounts below are expected USD per contract. Each row starts again with the unspent sample. The first two columns hold the platform-selected basket fixed. The remaining columns re-optimise using the specified matching bid and the 3.8 cost model. No roll-forward of inventory between scenarios.

| Input rule | Platform bid 2 | Same basket bid 3 | Net bid 2 | Net bid 2 with 0% variable funding fee |
|---|---:|---:|---:|---:|
| Original available | +7.867 | +5.096 | −1.903 | +1.344 |
| Remove original | +5.282 | +2.850 | −3.044 | −0.297 |
| Remove all Falak | −1.371 | −1.740 | −5.487 | −4.316 |
| Exclude Arabesque | −1.371 | −1.740 | −5.487 | −4.316 |

The 3.7 platform choice had a 60% model probability of loss and a −0.927 exit estimate. Applying 3.8 costs to those same ten items yields −1.973. Re-optimising under those costs gives −1.903. With the original removed, the corresponding best estimates at bids 1 and 3 are −1.688 and −4.917. Every second-bid upper bound in this sample was already negative before charging the fixed cost. Pooling fixed fees alone cannot solve this case under simultaneous pre-funding.

The platform model reserves 3% on inputs and deducts 2% at sale. The exit scenario adds a 3% haircut on revenue, 3.9% plus 0.35 for funding, 1.5% plus an assumed 1 for withdrawal. The 3.8 scenario also applies a 1% conversion loss and 14 days of capital at 5% yearly. These parameters are illustrative. They omit taxes, reversals and actual settlement risk.

## Four public panels and one forward check

Each panel uses two source observations. Keep listings with consistent attributes in both, charge the higher ask, and cap the smaller of two public maximum bids by the visible ask floor. The bid proxy has no buyer eligibility or depth guarantee. Across 11:20:13–11:33:24 UTC+8, there were 919,238 / 919,484 / 916,645 / 914,155 matched inputs before removing the pivot and collections capable of producing Tec-9. Across eight grade and tracking strata, the highest one-contract net upper bounds on the covered priced set were −0.986 / −0.974 / −0.963 / −0.963.

- Fix nine inputs and solve for the admissible normalized wear and maximum spend on the tenth. Screened 56,255 positive-budget windows, keeping 3,433. Windows are conditional scenarios. They share inputs and cannot be counted as separate opportunities.
- Of the new or cheaper items against panel one, 1,361 / 1,806 / 2,038 fit a monitored series and wear interval. None reached even the baseline break-even threshold. Only the fourth panel had all source times after the first watch list was recorded at 11:29:37. It shared a bid timestamp with the third.
- Allow two changes with a joint price cap and a combined wear interval. Of 6,617 selected rules, 5,381 retained all eight inputs in the last panel. There were no hits. This comparison is retrospective.
- In the Classified pool excluding Arabesque, just 222 of 997 original nine-input windows retained all nine. Capping each fixed input at three appearances in a twelve-window watch list increased final survivors from one to seven. The mean required discount rose from 46.5% to 55.0%. This is an exploratory trade-off with no measured profit improvement.
- Re-optimising over existing Classified materials while excluding the whole series required at least 6.362 off the total asks for a net 1 after a further 2% drop in receipts. In the closest basket, even the two largest prices combined amounted to only 5.776.

## Capacity

On the first panel only, allow unlimited bid capacity at the proxy price, with each input usable once. A scarcity-price certificate for Mil-Spec yields a contribution bound of 0.560050. Three other strata had indispensable single inputs and bounds of 0.252316, 0.044393 and 0.009036. No other stratum contributed positively. The combined upper bound of 0.865794 falls short of the single fixed charge of 1.340671. Doing nothing has zero cost. The bound does not cover replenishment over time.

## Next evidence

Run a separate, continuous observation of alternative collections. Nominate only after repricing a complete basket against eligible second orders. Confirm on the same ten items within 30 minutes, debit the inputs and reserve one unit of matching capacity for each possible output. Report missed windows, losses, uncovered prices and time gaps. A single day still cannot estimate sale proceeds after the trade protection period.

[Public quote specification](https://docs.waxpeer.com/api/buy-order/buy-orders-snapshot) · [Order lookup](https://docs.waxpeer.com/api/buy-order/buy-orders-v2) · [Illustrative fees](https://waxpeer.com/faq/fees-sell)
