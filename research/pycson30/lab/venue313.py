"""Offline venue choice inside one precomputed output-wear interval.

Use after the 3.13 wear-window and outcome-price filters. Pass one row
per asset quote. All money is USD. No account data or network is needed.
The caller must keep historical order books separate from live quotes.
"""
from collections import defaultdict
from dataclasses import dataclass
from math import isfinite

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

CARRY = 1 + .05 * 14 / 365
VARIABLE = 1.03 * 1.039 * CARRY
VENUE = .35 * CARRY
SHORTFALL = CARRY * 1.039 - .985 * .99
EXIT = .99


@dataclass(frozen=True)
class Offer:
    # signature can be a conservative local proxy, e.g. name and wear.
    signature: tuple
    collection: str
    venue: str
    price: float
    wear: float   # normalized to the specific input range
    income: float  # expected net receipts attributable to this input


def cost(spend):
    return EXIT + sum(VARIABLE * v + VENUE + SHORTFALL * max(0., 5 - 1.03 * v)
                      for v in spend.values())


def choose(rows, low, high, cap=6, required=(), timeout=25):
    """Maximize net EV over ten distinct inputs. Return None if infeasible.

    required, when nonempty, demands at least one quote in that set of
    venues. low and high are bounds on the SUM of normalized input wear.
    Raises on timeouts or ambiguous numerical boundaries. Always reprice
    actual outputs using original precision before accepting the result.
    """
    rows = tuple(rows)
    if not (0 <= low < high <= 10 and 1 <= cap <= 10):
        raise ValueError("invalid window or collection cap")
    by_asset, by_series, by_market = (defaultdict(list) for _ in range(3))
    for i, r in enumerate(rows):
        if (not r.signature or not r.venue or not r.collection or
                not isfinite(r.price) or r.price <= 0 or
                not isfinite(r.income) or r.income < 0 or not 0 <= r.wear <= 1):
            raise ValueError("invalid offer")
        group = by_asset[r.signature]
        if group:
            a = rows[group[0]]
            if (r.collection, r.wear, r.income) != (a.collection, a.wear, a.income):
                raise ValueError("conflicting identity")
        group.append(i)
        by_series[r.collection].append(i)
        by_market[r.venue].append(i)
    if len(by_asset) < 10:
        return None

    n, m = len(rows), len(by_market)
    # Binary decisions for quotes and venues, continuous shortfall per venue.
    objective = [r.price * VARIABLE - r.income for r in rows] + [VENUE]*m + [SHORTFALL]*m
    ii, jj, vv, bottom, top = [], [], [], [], []

    def add(terms, lo=-np.inf, hi=np.inf):
        for j, val in terms.items():
            ii.append(len(bottom))
            jj.append(j)
            vv.append(val)
        bottom.append(lo)
        top.append(hi)

    def ones(indices):
        return dict.fromkeys(indices, 1.)

    add(ones(range(n)), 10, 10)
    add({j: r.wear for j, r in enumerate(rows)}, low + 1e-9, high - 1e-9)
    for g in by_asset.values():
        if len(g) > 1:
            add(ones(g), hi=1)
    for g in by_series.values():
        add(ones(g), hi=cap)
    for t, g in enumerate(by_market.values()):
        add(ones(g) | {n+t: -10.}, hi=0)
        add({j: rows[j].price * 1.03 for j in g} | {n+t: -5., n+m+t: 1.}, lo=0)
    if required:
        add(ones(i for i,r in enumerate(rows) if r.venue in required), lo=1)
    matrix = coo_matrix((vv,(ii,jj)), shape=(len(bottom), n+2*m)).tocsr()
    result = milp(objective, integrality=np.r_[np.ones(n+m), np.zeros(m)],
                  bounds=Bounds(np.zeros(n+2*m), np.r_[np.ones(n+m), 5*np.ones(m)]),
                  constraints=LinearConstraint(matrix,bottom,top),
                  options={"mip_rel_gap": 0, "time_limit": timeout})
    if result.status == 2:
        return None
    if result.status != 0:
        raise RuntimeError(result.message)
    selected = tuple(i for i in range(n) if result.x[i] > .5)
    items = [rows[i] for i in selected]
    spent = defaultdict(float)
    for row in items:
        spent[row.venue] += row.price
    net = sum(r.income for r in items) - cost(spent)
    if (len(items) != 10 or len({r.signature for r in items}) != 10
            or not low < sum(r.wear for r in items) < high
            or any(sum(r.collection == c for r in items) > cap for c in by_series)
            or (required and not set(required).intersection(spent))
            or abs(net + result.fun + EXIT) > 1e-6):
        raise ArithmeticError("recheck selected rows or interval")
    return selected, net, -result.mip_dual_bound - EXIT
