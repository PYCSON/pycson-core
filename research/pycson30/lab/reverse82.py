"""Conditional WW Xiangliu fills versus posted asks. Offline research only.

A fill is an assumption, never inferred from an order or wear template. Retain
the entire wear interval of the reserved units and optimise the remaining
purchases. Only summary metrics leave the local input files.
"""
from collections import Counter
from itertools import product
import json
from pathlib import Path
import sys

import numpy as np
import spot315 as spot

c, e, r = spot.c, spot.e, spot.r
CS, SP, CH = 'CS20', 'Spectrum', 'Chroma 2'
SCOPE = (CS, SP, CH, e.T.D, e.T.S)
PAIR = {CS: 8, SP: 2}
AUG = 'StatTrak™ AUG | Death by Puppy (Field-Tested)'
WW = 'StatTrak™ CZ75-Auto | Xiangliu (Well-Worn)'
WILD = 'StatTrak™ AWP | Wildfire (Field-Tested)'


def gate(mix, bands, book):
    """Allow *each* product to lose its best visible group, independently.

    Income is minimised when all drop. Peak concentration is maximised when
    just the product being tested keeps its best group. This needs no linkage
    of the buyer labels between separately observed pages.
    """
    w = e.probabilities(mix, bands)
    if any(len(book.get(n, ())) < 5 for n in w):
        return None
    v = {n: [z[0] * (1-e.LOSS) for z in book[n][:5]] for n in w}
    if any(not all(np.isfinite(x) and x >= 0 for x in p)
           or sorted(p, reverse=True) != p for p in v.values()):
        raise ValueError('unordered book')
    if min(p[3] for p in v.values()) < 12:
        return None
    third = sum(w[n]*p[3] for n, p in v.items())
    peak = max(w[n]*p[2] / (third + w[n]*(p[2]-p[3])) for n, p in v.items())
    if peak > .45:
        return None
    gross = [sum(w[n]*p[i] for n, p in v.items())-e.EXTRA for i in (1, 2, 3, 4)]
    cap3 = min(gross[1]-1, gross[2]-c.EPS)
    return dict(ordinary=gross[:3], worst=gross[1:], peak=peak,
                cap3=cap3, cap4=min(cap3, gross[3]))


def regions(book):
    mask = {n: [100.] * len(p) for n, p in book.items() if len(p) >= 5}
    bands = {g: [(lo, hi, out[g]) for lo, hi, out in r.s.rv.L.windows(
        {g: r.s.EX[g]}, mask, 3, True, allow_single=True)] for g in SCOPE}
    for mix in e.universe(SCOPE):
        if len(mix) < 2 or not (CS in mix or SP in mix):
            continue
        for bb in product(*(bands[g] for g in mix)):
            if max(t[0] for t in bb) >= min(t[1] for t in bb):
                continue
            g = dict(zip(mix, bb))
            cap = gate(mix, g, book)
            if cap:
                yield mix, g, cap


class Residual:
    """All k held items are WW. Remaining collateral must not reuse that SKU."""
    def __init__(self, rows, k, unit, interval=(.38, .45)):
        if type(k) is not int or not 0 <= k <= 2 or not 0 < unit < 1e6:
            raise ValueError('invalid count or price')
        low, high = interval
        if not .38 <= low <= high <= .45 or low == .45:
            raise ValueError('WW range')
        self.held = k*unit
        self.k = k
        self.left, self.right = k*low/.56, k*high/.56
        pool = [x for x in rows if not k or x.title != WW]
        # Use the existing conflict matrix, with no alternative price columns.
        self.p = p = c.Panel(pool, 'eco_samples', prices={})
        self.lam = l = np.array([-30., -10., -4., -1., 0., .25, .5, 1., 2.,
                                 3., 4., 5., 6., 8., 10., 15., 25., 50., 100.])
        self.prefix = {}
        for g in p.groups:
            v, w, d = np.array([(a, x.wear, x.uncertainty)
                                for a, x in zip(p.cost, pool) if x.group == g]).T
            adjusted = v + l[:, None]*w + abs(l[:, None])*d
            self.prefix[g] = np.vstack((np.zeros(len(l)),
                np.sort(adjusted, axis=1)[:, :10].cumsum(axis=1).T))

    def need(self, mix, bands, pad=0.):
        e.probabilities(mix, bands)
        if not 0 <= pad < .05:
            raise ValueError('pad')
        n = Counter(mix)
        n[SP] -= self.k
        if n[SP] < 0 or any(g not in self.prefix or v >= len(self.prefix[g])
                             for g, v in (+n).items()):
            return None
        lo = 10*(max(bands[g][0] for g in mix)+pad)-self.left
        hi = 10*(min(bands[g][1] for g in mix)-pad)-self.right
        if lo >= hi:
            return None
        # Relax the identity constraints and price wear with signed multipliers.
        costs = sum(self.prefix[g][v] for g, v in (+n).items())
        bill = float(max(costs - self.lam*np.where(self.lam >= 0, hi, lo)))
        return +n, lo, hi, bill+self.held*r.RATE/e.FX

    def fit(self, need):
        n, lo, hi, floor = need
        p = self.p
        counts = [n[g] for g in p.groups]
        size = len(counts)+3
        lb, ub = p.lb[:], p.ub[:]
        lb[:size] = counts + [0, lo*1e4, -np.inf]
        ub[:size] = counts + [0, np.inf, hi*1e4-1e-5]
        z = e.milp(p.cost, integrality=1, bounds=e.Bounds(0, 1),
                   constraints=e.LinearConstraint(p.matrix, lb, ub),
                   options={'mip_rel_gap': 0.})
        if z.status == 2:
            return None
        if not z.success or abs(z.fun-z.mip_dual_bound) > 1e-6:
            raise ArithmeticError('unproven optimum')
        take = [x for x, y in zip(p.seq, z.x) if y > .5]
        left = sum(x.wear-x.uncertainty for x in take)
        right = sum(x.wear+x.uncertainty for x in take)
        face = sum(x.face_usd for x in take)*e.FX
        cost = (face+self.held)*r.RATE/e.FX
        if (Counter(x.group for x in take) != n or list(e.old.s.conflicts(take))
                or left < lo-1e-10 or right >= hi or cost < floor-1e-6
                or abs(face*r.RATE/e.FX-z.fun) > 1e-6):
            raise ArithmeticError('invalid residual solution')
        return dict(cost=cost, reserved_cny=self.held, remainder_cny=face,
                    material_counts=dict(Counter(x.title for x in take)),
                    sources=dict(Counter(x.source for x in take)),
                    mean_range=[(left+self.left)/10, (right+self.right)/10]), take

    def best(self, options, pad=0.):
        """Return best Q3, Q4 and joint margin. Raw choices stay local."""
        ranking = []
        for m, b, g in options:
            d = self.need(m, b, pad)
            if d is not None:
                ranking.append((m, b, g, d))
        leaders = {}
        for m, b, g, d in sorted(ranking, key=lambda t: t[3][3]-t[2]['cap4']):
            goals = dict(net3=g['worst'][1], net4=g['worst'][2],
                         gate3=g['cap3'], gate4=g['cap4'])
            if all(j in leaders and t-d[3] < leaders[j][0]-1e-7 for j, t in goals.items()):
                continue
            result = self.fit(d)
            if not result:
                continue
            detail, items = result
            info = c.annotate(dict(**detail, mix=m, conditional_units=self.k), g)
            for j, t in goals.items():
                margin = t-info['cost']
                if j not in leaders or leaders[j][0] < margin:
                    leaders[j] = margin, info, items
        return leaders


def inspect_pair(plan, book, bands, cap):
    """Distribution after a simultaneous deletion, including the bad tail."""
    w = e.probabilities(PAIR, bands)
    cases = {}
    for k in (3, 4):
        outcomes = {n: book[n][k][0]*(1-e.LOSS)-e.EXTRA-plan['cost'] for n in w}
        mean = sum(w[n]*v for n, v in outcomes.items())
        if abs(mean-plan['worst'][k-2]) > 1e-7:
            raise ArithmeticError('inconsistent payout')
        cases['q'+str(k)] = dict(ev=mean, losses=sum(w[n] for n in w if outcomes[n] < 0),
              pnl=outcomes, gross_budget_cny=cap['cap'+str(k)]*e.FX/r.RATE,
              reserved_limit_cny=cap['cap'+str(k)]*e.FX/r.RATE-plan['remainder_cny'])
    q4 = cases['q4']['ev']
    cases['extra_one_percent_cost'] = q4-.01*plan['cost']
    cases['extra_one_percent_proceeds'] = q4-.01*(cap['worst'][2]+e.EXTRA)
    cases['extra_seven_days'] = q4-plan['cost']/r.RATE*1.02*.05*7/365
    return cases


def joint(base, bands, cap, book, unit, pad=.005):
    """Minimise the larger of two bills, each valid for any WW pair.
    One cheapest representative per connected wear cluster for the two-basket
    witness. For a three-basket impossibility bound use ALL quotes instead.
    """
    if not 0 <= pad < .05 or not 0 < unit < 1e6:
        raise ValueError('invalid setting')
    if not base or any(x.title != AUG or x.marked or x.group != CS
                       or x.venue != 'proxy' or x.day != e.T.LATE
                       or not 0 < x.face_usd < 1e6 for x in base):
        raise ValueError('invalid support pool')
    lo = max(bands[g][0] for g in PAIR)
    hi = min(bands[g][1] for g in PAIR)
    low = 10*(lo+pad)-2*.38/.56
    high = 10*(hi-pad)-2*.45/.56
    budget = cap['cap4']*e.FX/r.RATE - 2*unit
    seq, stats = e.old.lab.i.unique_to(base, [])
    n = len(seq)
    out = dict(components=stats, pad=pad, eight_limit_cny=budget)
    if n < 16 or low >= high:
        return out
    price = np.array([x.face_usd*e.FX for x in seq])
    left = np.array([x.wear-x.uncertainty for x in seq])
    right = np.array([x.wear+x.uncertainty for x in seq])
    mat, lb, ub = [], [], []

    def line(row, a, b):
        mat.append(row)
        lb.append(a)
        ub.append(b)
    for row in np.eye(n):
        line(np.r_[row, row, 0.], 0., 1.)
    for j in (0, 1):
        def vec(row, weight=0.):
            return np.r_[row*(1-j), row*j, weight]
        line(vec(np.ones(n)), 8., 8.)
        line(vec(left)*1e4, low*1e4, np.inf)
        line(vec(right)*1e4, -np.inf, high*1e4-1e-5)
        line(vec(price, -1.), -np.inf, 0.)
    line(np.r_[price, -price, 0.], -np.inf, 0.)
    z = e.milp(np.r_[np.zeros(2*n), 1.], integrality=np.r_[np.ones(2*n), 0],
               bounds=e.Bounds(0., np.r_[np.ones(2*n), np.inf]),
               constraints=e.LinearConstraint(mat, lb, ub), options={'mip_rel_gap':0.})
    if z.status == 2:
        return out
    if not z.success or abs(z.fun-z.mip_dual_bound) > 1e-6:
        raise ArithmeticError('uncertified split')
    plans, used = [], []
    for mask in (z.x[:n]>.5, z.x[n:2*n]>.5):
        used.extend(x for x,take in zip(seq,mask) if take)
        if mask.sum()!=8 or left[mask].sum() < low-1e-10 or right[mask].sum() >= high:
            raise ArithmeticError('invalid split')
        bill = float(price[mask].sum())
        plan = dict(remainder_cny=bill, cost=(bill+2*unit)*r.RATE/e.FX,
                    mean_range=[(left[mask].sum()+2*.38/.56)/10,
                                (right[mask].sum()+2*.45/.56)/10])
        plans.append(c.annotate(plan, cap))
    if list(e.old.s.conflicts(used)) or abs(max(p['remainder_cny'] for p in plans)-z.fun)>1e-6:
        raise ArithmeticError('duplicate assets or cost mismatch')
    out['plans'] = plans
    # Two independent draws. Never credit the same group twice for identical
    # products. On a collision take the next distinct group for the second.
    w = e.probabilities(PAIR, bands)
    for q in (3, 4):
        if any(len(book[n]) <= q+1 for n in w):
            out['shared_q'+str(q)] = None
            continue
        mean = loss = 0.
        for a, b in product(w, repeat=2):
            cash = (book[a][q][0]+book[b][q+int(a==b)][0])*(1-e.LOSS)
            pnl = cash-2*e.EXTRA-sum(p['cost'] for p in plans)
            mean += w[a]*w[b]*pnl
            loss += w[a]*w[b]*(pnl < 0)
        initial = sum(p['worst'][q-2] for p in plans)
        out['shared_q'+str(q)] = dict(net=mean, loss_probability=loss,
                                      depth_cost=initial-mean)
    # Any three disjoint eight-item supports with full-WW coverage satisfy
    # this aggregate upper-wear constraint even with zero extra buffer.
    # Relax the lower edge and partition. A high lower bound rules them out.
    mat, lb, ub = [], [], []
    line(np.ones(len(base)), 24, 24)
    line([1e4*(x.wear+x.uncertainty) for x in base], -np.inf,
         3e4*(10*hi-2*.45/.56))
    for ix in e.old.s.conflicts(base):
        row = np.zeros(len(base))
        row[ix] = 1.
        line(row, 0., 1.)
    relax = e.milp([x.face_usd*e.FX for x in base], integrality=1,
                   bounds=e.Bounds(0.,1.), constraints=e.LinearConstraint(mat,lb,ub),
                   options={'mip_rel_gap':0.})
    if relax.status == 2:
        out['three'] = dict(infeasible=True)
    elif relax.success and abs(relax.fun-relax.mip_dual_bound) <= 1e-6:
        floor = float(relax.mip_dual_bound)/3
        out['three'] = dict(mean_floor_cny=floor, exceeds_budget=floor>budget+1e-6)
    else:
        raise ArithmeticError('unproven three-basket bound')
    return out


def research(pool, books, bidrows, current):
    ladder = spot.verified_ladder(bidrows)
    if not ladder:
        raise ValueError('no WW reference')
    unit = round(ladder[0]+.01, 2)
    offers = e.prepare(books)[0]
    book = e.book({n: [] for n in offers}, offers, 'eco')
    options = list(regions(book))
    focus = [t for t in options if t[0] == PAIR and WILD in t[1][CS][2]]
    if len(focus) != 1:
        raise ValueError('missing unique FT focus window')
    _, bands, cap = focus[0]
    full = {}
    for k in (0, 1, 2):
        leaders = Residual(pool, k, unit).best(options)
        if not leaders:
            raise ValueError('empty universe')
        full[str(k)] = {j: info for j, (_, info, _) in leaders.items()}
    # Re-plan from just the new AUG listings, without the historical input pool.
    base = [x for x in current if x.title == AUG]
    if not base:
        raise ValueError('missing current AUG')
    def fit(rows, pad=0.):
        if len(rows) < 8:
            return None, []
        z = Residual(rows, 2, unit).best(focus, pad)
        return z['gate4'][1:] if z else (None, [])
    first, picked = fit(base)
    if not first:
        raise ValueError('missing independent observed complement')
    # Do not count the same floats on a second site as an alternate supply.
    independent, matches = e.old.lab.i.unique_to(base, picked)
    second = fit(independent)[0]
    robust = {}
    for site in sorted({x.source for x in base}):
        robust[site] = fit([x for x in base if x.source == site])[0]
    ww = [x for x in current if x.title == WW]
    only_asks = Residual(base+ww, 0, unit).best(focus)
    visible = only_asks.get('gate4')
    limit = cap['cap4']*e.FX/r.RATE-first['remainder_cny']
    compatible = [x for x in ww if x.face_usd*e.FX <= limit-unit]
    return dict(status='Offline, no execution. k=1 and k=2 require unobserved passive fills.',
                settings=dict(fx=e.FX, cost_multiplier=r.RATE, exit_loss=e.LOSS,
                              extra=e.EXTRA, add_fen=1, min_Q2=1., max_contribution=.45),
                counts=dict(rows=len(pool), windows=len(options),
                            mixes=len({tuple(sorted(t[0].items())) for t in options}),
                            independent_windows=sum(set(t[0]).isdisjoint(e.G4) for t in options)),
                groups={n:len(offers[n]) for n in e.probabilities(PAIR,bands)},
                conditional_unit_cny=unit, leaders=full, pair_gate=cap,
                two_baskets=joint(base,bands,cap,book,unit),
                independent_eight=first, only_posted_WW=visible[1] if visible else None,
                extra_pad_002=fit(base,.002)[0], alternative_site=robust,
                disjoint_second=second, alternative_components=matches,
                outcomes=inspect_pair(first, book, bands, cap),
                WW_asks=len(ww), WW_components=e.old.lab.i.unique_to(ww, [])[1]['retained'],
                WW_at_simulated_unit=sum(x.face_usd*e.FX<=unit for x in ww),
                WW_under_second_limit_if_one_filled=len(compatible),
                WW_min_visible_cny=min((x.face_usd*e.FX for x in ww), default=None))


def run(root, first, second, eco, extra, original, independent, more, cz, b4, b2, delta, material):
    schema, groups = e.old.lab.scope(root)
    if schema[WW.split(' (')[0]] != (0.,.56) or schema[AUG.split(' (')[0]] != (0.,.4):
        raise ValueError('different wear schema')
    def intake(rows):
        return e.old.v.intake(rows, groups, schema, {'LIS','Land','Baltic','Trackly'})
    def domestic(rows):
        return e.old.v.intake([[n,f,p/e.FX,t] for n,f,p,t in rows], groups, schema, {'ECO'})
    common = r.intersection(*(r.read_panel(a,groups,schema)[0] for a in (first,second)))[1]
    prev = common + [x for x in domestic(eco) if x.group in e.G4] + intake(extra)
    additions = intake(more)
    glove = [x for x in additions if x.group == e.T.G]
    # The 7+3 pair of snapshots provides the Chroma 2 and CS20 input history.
    same = e.old.intersect(original, independent, groups, schema)[0]
    more_sp = [x for x in intake(original) if x.group == SP]
    recent = additions + domestic(cz) + domestic(eco)
    pool = [x for x in common+intake(extra)+same+more_sp+recent if x.group in SCOPE]
    if set(delta) != {t+' (Field-Tested)' for k in (CS,SP) for t,_,_ in r.s.EX[k]}:
        raise ValueError('wrong set of new exits')
    books = {**{n:b2[n] for n in e.old.NAMES}, **b4, **delta}
    result = research(pool, books, material[WW], recent)
    result['glove'] = dict(increment=e.old.lab.i.unique_to(glove, prev)[1],
       eight_before_after_cny={str(u): [spot.fit_eight(v,.215,.299,u)[0]*e.FX
                              for v in (prev, prev+glove)] for u in (.30,.33,.40)})
    return r.audit.rounded(result)


if __name__ == '__main__':
    if len(sys.argv) != 14:
        raise SystemExit('ARCHIVE FIRST SECOND ECO EXTRA INIT73 RECHECK73 MORE CZ B4 B2 DELTA MATERIAL')
    root, first, second, *paths = sys.argv[1:]
    def text(path):
        return Path(path).read_text(encoding='utf-8')
    print(json.dumps(run(root, *(list(map(json.loads, text(p).splitlines())) for p in (first,second)),
                         *(json.loads(text(p)) for p in paths)),
                     indent=2, ensure_ascii=False, allow_nan=False))
