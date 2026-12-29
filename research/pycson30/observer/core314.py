"""3.14. Offline bounded search for normal Classified inputs, all FT exits.
Prices in USD except for explicitly marked CNY inputs. Never executes orders.
"""
import math
from itertools import product
import struct
from collections import Counter, defaultdict
from decimal import Decimal, ROUND_CEILING

NAMES = {
    'F': 'M4A4 | Falak (Battle-Scarred)',
    'M': 'MP9 | Food Chain (Field-Tested)',
    'Z': 'Zeus x27 | Olympus (Field-Tested)',
    'A': 'AUG | Stymphalian (Field-Tested)',
}
NAMES.update(K='UMP-45 | K.O. Factory (Field-Tested)', H='XM1014 | Entombed (Minimal Wear)')
LOOKUP = dict(NAMES, S='USP-S | Cortex (Field-Tested)', P='MP9 | Food Chain (Well-Worn)')
EXPANSION = {'G':'Galil AR | Chromatic Aberration (Well-Worn)',
             'T':'XM1014 | XOXO (Field-Tested)', 'R':'AWP | Mortis (Field-Tested)'}
EXPANSION.update(D='AK-47 | Searing Rage (Field-Tested)', E='AK-47 | Searing Rage (Well-Worn)',
                 B='Glock-18 | Shinobu (Field-Tested)', L='Glock-18 | Shinobu (Well-Worn)')
CATALOG = {**LOOKUP, **EXPANSION}
FEVER = {k:CATALOG[k] for k in 'FPTKDEBL'}
ROTATE = {k:CATALOG[k] for k in 'FMPZSGTR'}


def series(key):
    return {'R':'A','S':'A','T':'M','G':'M','D':'K','B':'K'}.get(key[0],key[0])


EXITS = {
    'F': ('AK-47 | Consequence of the Jinn', 'AWP | Sovereign Flame'),
    'M': ('M4A4 | In Living Color', 'USP-S | The Traitor'),
    'Z': ('AK-47 | Inheritance', 'AWP | Chrome Cannon'),
    'A': ('M4A4 | Neo-Noir', 'MP7 | Bloodsport'),
}
EXITS.update(K=('AWP | Printstream','FAMAS | Bad Trip'),
             H=('AK-47 | Legion of Anubis','Desert Eagle | Printstream'))
BOOKS = [name+' (Field-Tested)' for pair in EXITS.values() for name in pair]
DOMESTIC = ('BUFF', 'UU', 'C5', 'X')
FX = 4.351 / .6487
BUY = 1.0722223808219178
SITE = .35067123287671226
RESIDUAL = .06584260273972603
SELL = .9084380382
MAX_SUM = 3795000000
UNIT = 1000000
CAP = math.ceil(5*UNIT/1.03)
LIMIT = 18000000


class Exhausted(Exception):
    """Resource limit hit. Do not present partial rankings as complete."""


def check(ok):
    if not ok:
        raise ValueError('invalid data')


def real(x, low, high):
    return type(x) in (int, float) and low <= x <= high


def asset(s, w):
    check((s in NAMES or s in ('S','G','R','T','D','B')) and real(w, 0, 1))
    if s == 'G':
        check(.38 <= w < .45)
    elif s == 'H':
        check(.07 <= w < .15)
    else:
        check((.45 <= w <= 1) if s == 'F' else (.15 <= w < (.45 if s in ('M','D','B') else .38)))
    # Only merge float-complete readings for the same normal skin. Collision
    # discards potential supply. An observed signature cannot prove ownership.
    return s + struct.pack('>f', w).hex()


def offer(s, w, venue, gross, fx=FX):
    check(venue in ('W', 'Market') + DOMESTIC and real(fx, 1, 20))
    check(real(gross, .01, 100000))
    price = Decimal(str(gross))
    if venue in DOMESTIC:
        price /= Decimal(str(fx))
    # Round *up* at one microdollar and 1e-9 normalized wear.
    micro = int((price*UNIT).to_integral_value(rounding=ROUND_CEILING))
    key = asset(s, w)
    w = struct.unpack('>f', bytes.fromhex(key[1:]))[0]
    norm = math.ceil(w * 1e9 / {'Z':.67, 'A':.63, 'H':.50, 'T':.90, 'R':.64}.get(s,1))
    return (key, venue, micro, norm)


def full_cost(inputs, extra=0):
    paid = Counter()
    for _, venue, p, _ in inputs:
        paid[venue] += p
    return (.99 + extra + BUY*sum(paid.values())/UNIT + SITE*len(paid)
            + RESIDUAL*sum(max(0, 5-1.03*u/UNIT) for u in paid.values()))


def pool(rows):
    d = defaultdict(dict)
    for r in rows:
        key, venue, p, wear = r
        if venue not in d[key] or p < d[key][venue][2]:
            d[key][venue] = r
    return d


def skim(groups):
    """Discard quotes with six cheaper-or-equal, lower-wear alternatives
    on the same venue. At most six slots can be used for this skin."""
    by_site = defaultdict(list)
    for g in groups:
        for venue, row in g.items():
            by_site[venue].append(row)
    reduced = []
    for offers in by_site.values():
        six = []
        for r in sorted(offers, key=lambda r: (r[2], r[3], r[0])):
            if len(six) == 6 and six[-1] <= r[3]:
                continue
            six = sorted(six+[r[3]])[:6]
            reduced.append(r)
    return pool(reduced).values()


def trim(state):
    # For any later spend vector, an existing venue can lose its entire
    # residual penalty. A venue already used by the competitor can never
    # add an activation charge. Compare against a few valid witnesses only.
    witness = {}
    kept = defaultdict(list)
    groups = []
    for profile, line in state.items():
        for w, p, rows in line:
            groups.append((w, p, profile, rows))
    for w, p, profile, rows in sorted(groups):
        sites = frozenset(m for m, _ in profile)
        residual = {m: RESIDUAL*max(0, 5*UNIT-1.03*x) for m, x in profile}
        dominated = False
        for prior, (q, old) in witness.items():
            if q > p:
                continue
            penalty = SITE*UNIT*len(prior-sites)
            if penalty > BUY*(p-q):
                continue
            penalty += sum(max(0, v-residual.get(m, 0)) for m, v in old.items())
            if BUY*(p-q) >= penalty+1e-5:
                dominated = True
                break
        if not dominated:
            if sites not in witness or p < witness[sites][0]:
                witness[sites] = p, residual
            kept[profile].append((w, p, rows))
    return kept


def frontier(groups, budget):
    # State: count, venue expenditures capped at the residual breakpoint.
    # Within a state, less wear and lower total quote dominate for all future
    # choices. Iterate by asset, descending count, to prohibit double use.
    states = [defaultdict(list) for _ in range(7)]
    states[0][()] = [(0, 0, ())]
    for choices in sorted(skim(groups), key=lambda g: min(r[2] for r in g.values())):
        for k in range(6, 0, -1):
            touched = set()
            for profile, source in states[k-1].items():
                for venue, r in choices.items():
                    z = dict(profile)
                    z[venue] = min(CAP, z.get(venue, 0)+r[2])
                    tag = tuple(sorted(z.items()))
                    dest = states[k][tag]
                    touched.add(tag)
                    budget[0] -= len(source)
                    if budget[0] < 0:
                        raise Exhausted
                    dest.extend((w+r[3], p+r[2], a+(r,)) for w, p, a in source if w+r[3] < MAX_SUM)
            for tag in touched:
                keep, last = [], math.inf
                for rec in sorted(states[k][tag]):
                    if rec[1] < last:
                        keep.append(rec)
                        last = rec[1]
                states[k][tag] = keep
            if len(states[k]) > 16:
                states[k] = trim(states[k])
    return [sorted((r for line in state.values() for r in line), key=lambda r: r[1])
            for state in states]


def combine(left, right, budget):
    """Compress disjoint groups before another join. No wear or price bins."""
    buckets = defaultdict(list)
    budget[0] -= len(left)*len(right)
    if budget[0] < 0:
        raise Exhausted
    n = 0
    for w, p, group in left:
        for u, q, other in right:
            if w+u >= MAX_SUM:
                continue
            rows = group+other
            spent = {}
            for _, site, price, _ in rows:
                spent[site] = min(CAP, spent.get(site,0)+price)
            buckets[tuple(sorted(spent.items()))].append((w+u,p+q,rows))
            n += 1
            if n > 250000:
                raise Exhausted
    for tag, line in buckets.items():
        best = math.inf
        out = []
        for rec in sorted(line):
            if rec[1] < best:
                best = rec[1]
                out.append(rec)
        buckets[tag] = out
    return [v for line in trim(buckets).values() for v in line]


def join(lists, extra, budget):
    lists = sorted(lists, key=len)
    if any(not line for line in lists):
        return None
    while len(lists)>3:
        merged = combine(lists[0],lists[1],budget)
        if not merged:
            return None
        lists = sorted(lists[2:]+[sorted(merged, key=lambda r:r[1])],key=len)
    mins = [sum(line[0][1] for line in lists[j:]) for j in range(len(lists)+1)]
    lowest = [sum(min(x[0] for x in line) for line in lists[j:]) for j in range(len(lists)+1)]
    best, total = None, math.inf

    def visit(j, w, p, rows):
        nonlocal total, best
        if j == len(lists):
            cost = full_cost(rows, extra)
            if cost < total:
                best, total = rows, cost
            return
        for d, q, v in lists[j]:
            budget[0] -= 1
            if budget[0] < 0:
                raise Exhausted
            if .99+extra+SITE+BUY*(p+q+mins[j+1])/UNIT > total+1e-10:
                break
            if w+d+lowest[j+1] < MAX_SUM:
                visit(j+1, w+d, p+q, rows+v)
    visit(0, 0, 0, ())
    return best


def assess(rows, bids, extra=0):
    check(len(rows) == len(set(r[0] for r in rows)) == 10 and real(extra, 0, 10000))
    counts = Counter(series(r[0]) for r in rows)
    check(max(counts.values()) <= 6)
    mean = sum(r[3] for r in rows)/1e10
    check((.2316 if 'A' in counts else .215 if 'H' in counts else .1905) <= mean < .3795)
    cost = full_cost(rows, extra)
    probs = {s+str(i): n/20 for s, n in counts.items() for i in (0, 1)}
    nets, peak, loss, worst, safety = [], None, None, None, None
    for k in range(3):
        if any(len(bids.get(o, ())) <= k for o in probs):
            nets.append(None)
            continue
        receipts = {o: bids[o][k]*SELL/1000 for o in probs}
        ev = sum(probs[o]*v for o, v in receipts.items())
        nets.append(ev-cost)
        if k == 2:
            peak = max(probs[o]*v for o, v in receipts.items())/ev
            loss = sum(probs[o] for o, v in receipts.items() if v < cost)
            worst = min(receipts.values())-cost
            safety = min(bids[o][2]*.9506*.98/1000 for o in probs) >= 12
    passed = (all(x is not None for x in nets) and nets[2] > 0 and nets[1] >= 1
              and peak <= .45 and safety)
    return dict(mix=' '.join(s+str(counts[s]) for s in NAMES if counts[s]),
                mean=mean, cost=cost, net=nets, peak=peak, loss=loss, worst=worst,
                floor_ok=safety, pass_model=passed, items=rows)


def search(rows, bids, extra=0, budget=LIMIT):
    """Best complete third-order route for each mix in a fixed search scope."""
    d, work = pool(rows), [budget]
    check(len(d) <= 5000)
    fronts = {}
    def table(s, floor=0):
        if (s, floor) not in fronts:
            groups = [v for key,v in d.items()
                      if (key[0]==s if s=='S' else series(key)==s)
                      and next(iter(v.values()))[3] >= floor]
            fronts[s,floor] = frontier(groups, work)
        return fronts[s,floor]
    answers = []
    for f, m, z in product(range(7),repeat=3):
        a = 10-f-m-z
        if not 0 <= a <= 6:
            continue
        counts = dict(F=f, M=m, Z=z, A=a)
        active = [(s,k) for s,k in counts.items() if k]
        lists = [table(s)[k] for s,k in active]
        if not all(lists):
            continue
        # A dominated quote might be needed at a *lower* band boundary.
        # Use a restricted subset when the theoretical minimum can cross
        # it. Rejecting some valid baskets is preferable to wrong wear.
        lower = 2316000000 if a else 1905000000
        inputs = join(lists, extra, work)
        if inputs and sum(r[3] for r in inputs)<lower:
            # Cortex is eligible in regular Clutch mixes too. Its float can be
            # below the Clutch floor, unlike Stymphalian or Mortis FT.
            lists = [table(s,lower//10)[k] for s,k in active]
            inputs = join(lists, extra, work)
        if inputs:
            answers.append(assess(inputs, bids, extra))
    # Fixed stress pattern from the independent 3.14.6 sensitivity run.
    # F4 alone guarantees a high enough floor with M2 and K4.
    if all(table(s)[k] for s,k in [('F',4),('M',2),('K',4)]):
        inputs=join([table('F')[4],table('M')[2],table('K')[4]],extra,work)
        if inputs:
            answers.append(assess(inputs,bids,extra))
    # Dedicated six-collection probe, including the observed 4+2+1+1+1+1.
    # Even the minimum wear sum (F3 M3 Z1 S1 K1 H1) exceeds 2.316.
    if all(table(s)[1] for s in 'FMSZKH'):
        for f in (3,4,5):
            lists = [table('F')[f],table('M')[6-f]]+[table(s)[1] for s in 'ZSKH']
            inputs = join(lists, extra, work)
            if inputs:
                answers.append(assess(inputs, bids, extra))
    return sorted(answers, key=lambda b: (b['net'][2] is not None,
                  b['net'][2] if b['net'][2] is not None else -b['cost']), reverse=True)


def audit(rows, bids, extra=0, last=None):
    plans = search(rows, bids, extra)
    valid = [b for b in plans if b['net'][2] is not None]
    best = next(iter(valid), None)
    frozen, same, kept = None, None, None
    now = pool(rows)
    if last:
        old = last['items']
        same = sum(k in now for k, *_ in old)
        v = [now[k][m] for k, m, *_ in old if m in now.get(k, {})]
        kept = len(v)
        if kept == 10:
            frozen = assess(v, bids, extra)
    reserve = None
    if best:
        used = {r[0] for r in best['items']}
        remain = [r for r in rows if r[0] not in used]
        try:
            reserve = next((p for p in search(remain, bids, extra) if p['net'][2] is not None), None)
        except Exhausted:
            reserve = 'LIMIT'
    return dict(unique=len(now), quotes=len(rows), feasible=len(plans), covered=len(valid),
                best=best, six=next((b for b in valid if 'H' in b['mix']),None),
                no_falak=next((b for b in valid if 'F' not in b['mix']), None),
                passing=next((b for b in valid if b['pass_model']), None),
                reserve=reserve, last_seen=same, last_same_venue=kept, last_repriced=frozen,
                missing=[k for k in (s+str(i) for s in NAMES for i in (0,1)) if len(bids.get(k, [])) < 3])


def frozen_probe(bids, extra=0):
    # Deliberately independent of current supply. This is a historical cost
    # comparison for the exit book, never a member of the opportunity set.
    weights = dict(F=4,M=2,Z=1,A=1,K=1,H=1)
    old = 89.25223875081369 + extra
    results = []
    for rank in range(3):
        missing = [k for k in (s+str(i) for s in weights for i in (0,1)) if len(bids.get(k,[]))<=rank]
        if missing:
            results.append(None)
            continue
        cash = sum(n*bids[s+str(i)][rank] for s,n in weights.items() for i in (0,1))*SELL/20000
        results.append(cash-old)
    return dict(historical_cost=old, net=results)
