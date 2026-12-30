"""Necessary gross premium for a fixed rank. No market access or buyer inference.

Amounts are unrounded yuan and USD. Original fees follow same_window/verify.py.
The alternative gets optimistic standard C5 fees. Not for subsidies or VIP.
"""
from fractions import Fraction as F
import json

H = F(".99") ** 2 / F("6.6994")
FIXED = F(".99")
R = F(".99") / F(".985")
# Original loses <1 fen on sale rounding, <1 yuan on withdrawal.
# Grant the alternative up to one fen of favorable sale rounding and
# ignore withdrawal charges beyond 1%. Higher fees only lower its cap.
LOSS = F("1.0099")
BONUS = F(".0099")
B = (R - 1) * FIXED + H * (R * LOSS + BONUS)
SLOPE = H * F(".99") ** 2
COST_LIMIT = (R - B) / (R - 1)


def exact(x):
    if type(x) not in (int, F):
        raise TypeError("use unrounded int or Fraction")
    return F(x)


def cap(spend, original_ev, premium=0):
    """Upper bound only. Use the same rank, all-in cost and weights.

    premium bounds the change in weighted gross bids in CNY from above.
    The default tests the hypothesis of no increase, NOT an observed market.
    """
    spend = exact(spend)
    if spend <= 0:
        raise ValueError("positive all-in spend required")
    return R * exact(original_ev) + (R - 1) * spend + B + SLOPE * exact(premium)


def required_premium(spend, original_ev, target):
    """Necessary change in weighted CNY bids. Never a sufficiency test."""
    return (exact(target) - cap(spend, original_ev)) / SLOPE


def directed(x, up):
    # Round upper bounds up, necessary minima down.
    k = -1 if up else 1
    units = k * ((k * x * 1_000_000) // 1)
    return ('-' if units < 0 else '') + '%d.%06d' % divmod(abs(units), 1_000_000)


def report():
    rows = []
    for cost in (40, 100, F("167.47"), F("167.48")):
        rows.append(dict(all_in_usd=directed(cost, False),
                         rank3_no_premium_cap_usd=directed(cap(cost, -1), True),
                         required_rank3_premium_cny=directed(required_premium(cost, -1, 0), False),
                         rank3_positive_ruled_out_if_no_premium=cap(cost, -1) <= 0))
    return dict(kind="analytical_bound_only", market_windows_added=0,
                net_receipts=None, assumed_original_rank3_ev_usd=-1,
                cost_limit_usd_floor=directed(COST_LIMIT, False), scenarios=rows)


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
