# The optimisation model

How "which ten skins should go into a trade-up contract" becomes a knapsack problem that can be solved
exactly for the whole market. Code: [`pycson_scan/solver.py`](../pycson_scan/solver.py).

## 1. Rules of the game

A contract takes $n = 10$ inputs of one rarity tier (all StatTrak or none) and returns one skin of the next
tier.

- **Which output.** If $n_c$ inputs come from collection $c$, and that collection has $m_c$ skins in the
  next tier, each of them appears with probability $\dfrac{n_c}{n} \cdot \dfrac{1}{m_c}$.
- **Which wear.** Each input $i$ has a float $f_i$ inside its skin's range $[\min_i, \max_i]$. Its
  normalised position is $a_i = \dfrac{f_i - \min_i}{\max_i - \min_i}$, and $A$ is the average of the ten
  positions. An output $o$ then has float $f_o = \min_o + A\,(\max_o - \min_o)$, which falls into one of five
  wear bands with very different prices.

So ten decisions interact through two things only: how many inputs each collection gets, and the average
position $A$.

## 2. The decomposition

Let $V_o(A)$ be the realistic sale value of output $o$ at the wear implied by $A$. The expected value of a
contract is

$$\sum_c \frac{n_c}{n} \cdot \frac{1}{m_c} \sum_{o \in c} V_o(A)
\;=\; \sum_{i=1}^{n} v_{c(i)}(A),
\qquad v_c(A) = \frac{1}{n\,m_c}\sum_{o \in c} V_o(A).$$

Each input contributes the "slot value" $v_c(A)$ of its own collection, whatever the other nine are. With
price $p_i$:

$$\text{profit} \;=\; \sum_{i=1}^{n} \bigl(v_{c(i)}(A) - p_i\bigr)
\qquad\text{subject to}\qquad \sum_{i=1}^{n} a_i \le n\,A .$$

For a fixed $A$ this is a **knapsack**: pick exactly $n$ units, each with score $s_i = v_{c(i)}(A) - p_i$ and
weight $a_i$, under a weight budget $nA$. Mixing collections needs no special handling, because the
collection shares are already inside the per-input scores.

## 3. Only a few values of $A$ matter

$V_o(A)$ changes only where an output crosses a wear boundary (0.07, 0.15, 0.38, 0.45). For each output
those are at most four values of $A$; the union over all collections of a rarity tier gives the complete
candidate list, typically a few hundred values. Between two neighbouring candidates every slot value is
constant, so the larger $A$ (the looser budget) is never worse. The solver therefore solves one knapsack per
candidate and keeps the best contract at each.

## 4. Offers

An offer is "up to $q$ units at price $p$ with position $a$":

- a **band quote**: the cheapest listings of a wear band on one marketplace, with the worst float of that
  band (no float picking needed). Depth is limited: about 10% of the listing count at the quote, then an
  estimated second tier at +15%;
- an **individual listing** with its exact float, when listing-level data is available. Real listings of an
  item replace the estimated depth for that marketplace, so depth is never counted twice.

One snapshot produces about 33,800 offers in 8 groups (rarity tier × StatTrak).

## 5. Solving one knapsack exactly

For one candidate $A$ and several thousand offers:

1. **Dominance pruning.** An offer is dropped if at least $n$ units exist with a score at least as high and a
   position at least as low.
2. **Quick exit.** If the $n$ best scores already fit the budget, that is the optimum.
3. **Lagrangian bound.** For any $\lambda \ge 0$, the best $n$ units by $s_i - \lambda a_i$ plus $\lambda nA$
   is an upper bound. Minimising over $\lambda$ gives a tight bound; if it is below the required profit the
   candidate is skipped.
4. **Incumbent.** Top-$n$ sets at multipliers near the smallest feasible $\lambda$ give a feasible contract.
5. **Reduced-cost fixing.** If forcing an offer into the solution pushes the Lagrangian bound below the
   incumbent, no better solution contains it, and it is removed. This usually leaves a few dozen offers.
6. **Core problem.** If many offers survive, an exact dynamic programme on the 40 best by adjusted score
   gives a stronger incumbent, and step 5 is repeated.
7. **Dynamic programme.** States are (units chosen, total weight on a grid of 2,000 steps) with the best
   score and the picks that reach it. Offers are taken in falling score order, so a partial set that cannot
   reach the incumbent even with the best remaining scores is skipped.

Weights are rounded **up** to the grid, so a contract returned by the solver always satisfies the true float
budget; the cost is a slightly conservative budget (at most $n/2000$ in total position).

Every pruning step is exact: it only removes offers or states that cannot be part of a better solution.
The tests check this against brute-force enumeration on small instances and against the plain dynamic
programme on random instances with hundreds of listing-like offers.

| | Steps 1–3 and a plain DP | Adding steps 4–7 |
|---|---|---|
| Whole market, 33,804 offers, three required returns, one core | 114 s | 18.7 s |
| With about 13,000 extra exact-float listings, one required return, one core | 380 s | 12.7 s |

## 6. Valuation and ranking

- **Exit value.** Outputs are valued net of marketplace fees at a realistic exit price that takes the bid
  side into account, and never above the value of a better wear of the same skin (outlier guard).
- **Risk.** A contract's result varies for two reasons: which output drops (a lottery with known odds) and
  how prices move during the 7-day trade lock (calibrated from one year of daily prices, by price band).
  Contracts are ranked by expected profit divided by the combined standard deviation.
- **Hurdles.** The solver is run at required returns of 0%, 5% and 10% so that small, capital-efficient
  contracts are found as well as the largest absolute profit.

## 7. What the model does not capture

- Fills: the quoted listing may be gone, and buying moves the price.
- Float premiums inside a wear band, unless individual listings are supplied. A live check showed these
  premiums are large exactly at trade-up thresholds (see [FINDINGS.md](FINDINGS.md)).
- Pattern, sticker and other collector premiums.
