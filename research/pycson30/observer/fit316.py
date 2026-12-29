"""Offline single-snapshot fit. Use one venue and a single, explicit bid ladder."""
from functools import lru_cache
from itertools import combinations_with_replacement
from math import ceil

import engine315 as e
import pulse315 as p
from feed316 import P

CLASSIC = (p.G[1], p.G[3], p.G[2], p.G[0])
GROUPS = CLASSIC + ('Gallery', 'CS20')
R1612 = dict(zip(CLASSIC, (1, 6, 1, 2)))
G55 = {'Gallery': 5, 'CS20': 5}
SCALE = 10*e.UNIT
LIMIT = 22_000_000


@lru_cache(maxsize=1)
def _patterns():
    """Only static profiles are cached. Never carry quotes across observations."""
    bounds = {}
    for g in GROUPS:
        outputs = {n: spec for n, spec in P['outputs'].items() if spec[0] == g}
        bounds[g] = tuple(ceil(v*SCALE) for v in e.target.limits({'outputs': outputs}))
    patterns = []
    for seq in combinations_with_replacement(GROUPS, 10):
        if seq[0] == seq[-1]:
            continue
        counts = {g: seq.count(g) for g in GROUPS}
        jobs = tuple((g, n) for g, n in counts.items() if n)
        lo = max(bounds[g][0] for g, _ in jobs)
        hi = min(bounds[g][1] for g, _ in jobs)
        legs = tuple(e.weight(P, counts).items())
        slots = ['best', 'best3']
        if all(g in CLASSIC for g, _ in jobs):
            slots.append('classic')
        if dict(jobs) == R1612:
            slots.append('r1612')
        if dict(jobs) == G55:
            slots.append('g55')
        patterns.append((jobs, lo, hi, legs, tuple(slots)))
    return tuple(patterns)


def _margin(net):
    return min(net[0]-1., net[1]-2*e.EPS, net[2])


def _bill(mills):
    return e.expense({'W': mills/1000})-.99  # The sale charge is already in cash.


def _cheapest(jobs, lo, hi, decks, proj, layers, work):
    cheapest = tuple(x for g, n in jobs for x in decks[g][:n])
    if lo <= sum(x.norm for x in cheapest) < hi:
        return sum(x.price for x in cheapest), cheapest
    cols = []
    for g, n in jobs:
        key = g, lo, hi
        if key not in layers or len(layers[key]) <= n:
            layers[key] = e.pieces(decks[g], n, lo, hi, work)
        cols.append((layers[key][n], proj[g, n]))
    cols.sort(key=lambda pair: len(pair[0]))
    suffix = [(0,)*len(p.SLOPES)]
    for _, vals in reversed(cols):
        suffix.append(tuple(a+b for a, b in zip(suffix[-1], vals)))
    return p.cheapest([col for col, _ in cols], lo, hi, work, suffix[::-1])


def solve(rows, book, extra=0.0):
    """Maximize joint margin, keeping a separate pure third-bid benchmark.

    eligible counts order-qualified mixes before testing whether the target
    grades can coexist. compatible also requires a common guarded wear band.
    A missing exit, material shortage or search limit never yields a fake fit.
    """
    if len(rows) > 4000:
        raise e.Budget('row limit')
    extra = e.amount(extra)
    work = e.Work(LIMIT)
    if any(r[1] != 'W' for r in rows):
        raise ValueError('Waxpeer rows required')
    items = e.merge(e.item(P, row) for row in rows)
    decks = {g: tuple(x for x in items if P['inputs'][x.skin][0] == g) for g in GROUPS}
    proj = {(g, n): vals for g in GROUPS
            for n, vals in enumerate(zip(*p.projections(decks[g])))}
    # Same sale fees and one-order withdrawal as desk315.exits. Only the
    # original third, fourth and fifth orders enter the net proceeds.
    cash = {n: tuple(.99*(e.SELL*x-.99) for x in v[2:5])
            for n, v in e.ladder(P, book).items() if len(v) >= 5}
    cash = {n: v for n, v in cash.items() if v[1] >= 12}
    result = dict(best=None, best3=None, classic=None, r1612=None, g55=None,
                  eligible=0, compatible=0)
    todo = []
    for jobs, lo, hi, legs, slots in _patterns():
        if any(n not in cash for n, _ in legs):
            continue
        income = tuple(sum(w*cash[n][k] for n, w in legs) for k in range(3))
        if any(w*cash[n][0] > .45*(income[1]+w*(cash[n][0]-cash[n][1]))+1e-10
               for n, w in legs):
            continue
        result['eligible'] += 1
        # E.g. CS20 requires mean >= .301, but Glove requires mean < .299.
        if lo >= hi:
            continue
        result['compatible'] += 1
        if any(job not in proj for job in jobs):
            continue
        # Integer lower bound on the bill from tilted-price projections.
        cols = zip(*(proj[job] for job in jobs))
        lb = max(sum(vals)-s*(hi if s >= 0 else lo) for s, vals in zip(p.SLOPES, cols))
        floor = _bill((lb+e.UNIT-1)//e.UNIT)+extra
        todo.append((_margin(income)-floor, income[1]-floor, jobs, lo, hi, income, slots))

    scores = {}
    layers = {}
    for bound, third, jobs, lo, hi, income, slots in sorted(todo, reverse=True):
        if all(slot in scores and (third if slot == 'best3' else bound) < scores[slot]-1e-8
               for slot in slots):
            continue
        fit = _cheapest(jobs, lo, hi, decks, proj, layers, work)
        if fit is None:
            continue
        face, picks = fit
        total = sum(x.norm for x in picks)
        if len({x.key for x in picks}) != 10 or not lo <= total < hi:
            raise ArithmeticError('invalid fit')
        cost = _bill(face)+extra
        net = [v-cost for v in income]
        answer = dict(mix=dict(jobs), cost=cost, mean=total/SCALE, net=net,
                      margin=_margin(net), items=[x.export() for x in picks])
        for slot in slots:
            score = net[1] if slot == 'best3' else answer['margin']
            if slot not in scores or score > scores[slot]:
                result[slot] = answer
                scores[slot] = score
    return result
