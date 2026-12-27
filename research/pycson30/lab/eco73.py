"""Offline ECO / Waxpeer study. Nothing here confirms a fill or downloads a book.
All prices in USD after fees except raw ECO rows in CNY. Anonymous labels
are short-lived comparison groups, never a verified buyer identifier.
"""
from collections import Counter
from itertools import combinations_with_replacement, combinations
import json
import math
from pathlib import Path
import sys

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

import backup73 as old
import reverse1612 as rev

FX = 7.1433 / 1.0695
T = old.t
G4 = (T.D, T.G, T.S, T.B)
G2 = (old.lab.C, old.lab.H)
MODES = ('wax', 'eco', 'separate', 'one', 'pool')
LOSS, EXTRA = .01, .35


def eco_net(price, fx=FX):
    """Pessimistic whole-yuan rounding of Alipay fee. Retain $1 reserve."""
    if (type(price) not in (int, float) or not 0 < price < 1e6
            or not 0 < fx < 100 or abs(price*100-round(price*100)) > 1e-6):
        raise ValueError('CNY quote')
    fee = max(1, (round(price*100)+9999)//10000)
    return max(0., (price-fee)*.99/fx-1.)


def prepare(rows, fx=FX):
    """One best unrestricted visible bid per label and title. Reject unknown
    status, skip visible special conditions. No claim of hidden eligibility.
    """
    clean = {}
    buyers = Counter()
    info = {}
    for n, lines in rows.items():
        offers = {}
        explicit = 0
        for label, qty, price, limited in lines:
            if (type(label) is not int or label < 0 or type(qty) is not int
                    or not 1 <= qty <= 999 or type(limited) is not bool):
                raise ValueError('unusable row')
            cash = eco_net(price, fx)
            if limited:
                explicit += 1
                continue
            offers[label] = max(cash, offers.get(label, 0.))
        clean[n] = offers
        buyers.update(offers.keys())
        info[n] = dict(visible=len(lines), units=sum(x[1] for x in lines),
                       restricted=explicit, groups=len(offers))
    return clean, dict(by_title=info, groups=len(buyers),
                       spanning_titles=sum(x >= 2 for x in buyers.values()),
                       max_titles=max(buyers.values(), default=0))


def book(wax, offers, mode, removed=(), shock=0.):
    """Separate = compare k-th to k-th. No borrowing the other site's
    better orders. Pooled = rank after combining, conditional only.
    """
    if mode not in MODES or set(wax) != set(offers) or not 0 <= shock < 1:
        raise ValueError('incompatible books')
    result = {}
    for n, line in wax.items():
        if (list(line) != sorted(line, reverse=True) or
                any(type(x) not in (float, int) or not 0 < x < 1e6 for x in line)):
            raise ValueError('Waxpeer prices')
        w = [(old.v.net(old.W, p), old.W) for p in line]
        e = sorted(((p*(1-shock), 'ECO') for k, p in offers[n].items()
                    if k not in removed), reverse=True)
        if mode == 'separate':
            result[n] = [max(z[i] for z in (w,e) if i < len(z))
                         for i in range(max(len(w), len(e)))]
        elif mode in ('wax', 'eco'):
            result[n] = w if mode == 'wax' else e
        else:
            result[n] = sorted(w+(e[:1] if mode == 'one' else e), reverse=True)
    return result


def probabilities(mix, groups):
    if (sum(mix.values()) != 10 or any(type(v) != int or v <= 0 for v in mix.values())
            or any(len(groups[g][2]) != 2 for g in mix)):
        raise ValueError('two outputs per collection, ten inputs')
    w = {n:k/20 for g,k in mix.items() for n in groups[g][2]}
    if len(w) != 2*len(mix):
        raise ValueError('ambiguous outcome')
    return w


def score(mix, groups, ladder, cost, loss=0., extra=0.):
    """Never substitute a first bid when later depth is unavailable."""
    if not 0 < cost < 1e6 or not 0 <= loss < 1 or not 0 <= extra < 1e6:
        raise ValueError('costs')
    w = probabilities(mix, groups)
    income = [old.v.score(w,ladder,0,k) for k in (2,3,4)]
    net = [None if p is None else p*(1-loss)-cost-extra for p in income]
    if net[1] is None or income[1] <= 0:
        return dict(net=net, eligible=False, ok3=False, ok4=False)
    r = {n:ladder[n][2][0]*(1-loss) for n in w}
    peak = max(w[n]*r[n] for n in w)/(income[1]*(1-loss))
    eligible = peak <= .45 and min(r.values()) >= 12
    ok = eligible and net[0] >= 1 and net[1] > old.TOL
    return dict(net=net, peak=peak, eligible=eligible, ok3=ok,
                ok4=ok and net[2] is not None and net[2] >= 0,
                loss3=sum(w[n] for n in w if r[n] < cost+extra),
                worst3=min(r.values())-cost-extra)


def cheapest(rows, mix, groups, pad=0., slots=0, cut=0., target=None):
    """Minimise cost without imposing a particular exit venue. The old
    solver screens Waxpeer concentration before choosing any material.
    Screen each book separately here. Handle overlap cliques explicitly.
    """
    probabilities(mix, groups)
    lo, hi = max(groups[g][0] for g in mix)+pad, min(groups[g][1] for g in mix)-pad
    seq = [x for x in rows if x.group in mix]
    if not 0 <= pad < .05 or any(x.marked or x.venue != 'proxy' or x.day != T.LATE
                                or not 0 < x.face_usd < 1e6 for x in seq):
        raise ValueError('measured asks only')
    if lo >= hi or any(sum(x.group == g for x in seq) < k for g,k in mix.items()):
        return None
    if type(slots) is not int or not 0 <= slots <= 2 or not 0 <= cut <= 1:
        raise ValueError('reprice at most two items')
    standard = len(seq)
    if slots:
        seq += [x for x in seq if target is None or x.source == target]
    n = len(seq)
    mat = [[int(x.group == g) for x in seq] for g in mix]
    lower, upper = list(mix.values()), list(mix.values())
    if slots:
        # Every special copy overlaps its own original. The interval
        # cliques also keep another venue from supplying that unit.
        mat.append([int(i >= standard) for i in range(n)])
        lower.append(slots)
        upper.append(slots)
    for members in old.s.conflicts(seq):
        line = np.zeros(n)
        line[members] = 1
        mat.append(line)
        lower.append(0)
        upper.append(1)
    mat.extend([[1e4*(x.wear+sign*x.uncertainty) for x in seq] for sign in (-1,1)])
    lower.extend([1e5*lo, -np.inf])
    upper.extend([np.inf, 1e5*hi-1e-5])
    prices = [T.pay(x)*(1-cut if i >= standard else 1.) for i,x in enumerate(seq)]
    res = milp(prices, integrality=1, bounds=Bounds(0,1),
               constraints=LinearConstraint(mat, lower, upper), options={'mip_rel_gap':0.})
    if res.status == 2:
        return None
    if not res.success or abs(res.fun-res.mip_dual_bound) > 1e-6:
        raise ArithmeticError('no cost certificate')
    picked = [x for x,a in zip(seq,res.x) if a > .5]
    mean = sum(x.wear for x in picked)/10
    err = sum(x.uncertainty for x in picked)/10
    special = picked[10-slots:]
    special_face = sum(x.face_usd for x in special)
    bill = (sum(x.face_usd for x in picked)-cut*special_face)*rev.RATE
    if (Counter(x.group for x in picked) != mix or list(old.s.conflicts(picked))
            or mean-err < lo-1e-10 or mean+err >= hi or abs(bill-res.fun) > 1e-6):
        raise ArithmeticError('invalid picks')
    return dict(cost=bill, special_face=special_face,
                special=dict(Counter(x.title for x in special)), mean=mean, room=min(mean-err-lo, hi-mean-err)+pad,
                sources=dict(Counter(x.source for x in picked)),
                materials=dict(Counter(x.title for x in picked)),
                breakout=sum(T.pay(x) for x in picked if x.group == T.B)), picked


def universe(choices):
    for row in combinations_with_replacement(choices,10):
        yield dict(Counter(row))


def sweep(pool, choices, groups, books, pad):
    scores = {key:[] for key in books}
    counts = Counter()
    for mix in universe(choices):
        counts['total'] += 1
        if len(mix) == 1:
            # Two outcomes imply at least one contribution >= 50%.
            counts['single'] += 1
            continue
        sol = cheapest(pool, mix, groups, pad)
        if sol is None:
            counts['infeasible'] += 1
            continue
        detail, _ = sol
        counts['solved'] += 1
        for mode, ladder in books.items():
            x = score(mix, groups, ladder, detail['cost'], LOSS, EXTRA)
            if x['eligible'] and x['net'][2] is not None:
                scores[mode].append(dict(mix=mix, **detail, **x))
    summary = {}
    for k, seq in scores.items():
        summary[k] = dict(eligible=len(seq), positive3=sum(x['ok3'] for x in seq),
                          positive4=sum(x['ok4'] for x in seq),
                          best3=max(seq,key=lambda z:z['net'][1],default=None),
                          best4=max(seq,key=lambda z:z['net'][2],default=None))
    return dict(counts=dict(counts), pad=pad, modes=summary)


def reverse(pool, mix, groups, pad, slots, cap, target=None):
    """Solve min over feasible baskets of (total-cap)/special spend.
    Each step fixes a common proportional discount on one or two tickets.
    A zero residual of the *global* cheapest bill certifies the threshold.
    """
    if not 1 <= slots <= 2 or not 0 < cap < 1e6:
        raise ValueError('discount budget')
    rate = 0.
    for _ in range(20):
        z = cheapest(pool,mix,groups,pad,slots,rate,target)
        if z is None:
            return dict(state='missing items')
        x, _ = z
        delta = x['cost']-cap
        value = x['special_face']*rev.RATE
        if (delta <= 0 and rate == 0.) or abs(delta) <= 1e-7:
            return dict(state='boundary', cut=rate, special=x['special'],
                        face=x['special_face'], budget=x['special_face']*(1-rate),
                        net_cost=x['cost'])
        if rate == 1. and delta > 0:
            return dict(state='insufficient')
        rate = min(1., max(0.,rate+delta/value))
    raise ArithmeticError('discount did not converge')


def adverse_labels(wax, bids, groups, mix, cost, count):
    labels = {k for n in probabilities(mix,groups) for k in bids[n]}
    if not 1 <= count <= len(labels):
        raise ValueError('removal size')
    results = [score(mix,groups,book(wax,bids,'pool',drop),cost,LOSS,EXTRA)
               for drop in combinations(sorted(labels),count)]
    return dict(cases=len(results), ok3=sum(x['ok3'] for x in results),
                ok4=sum(x['ok4'] for x in results),
                worst=[min(x['net'][i] for x in results) for i in range(3)])


def focus(pool, fresh, mix, groups, pad, wax, bids, books, detailed=True):
    before = cheapest(pool,mix,groups,pad)
    combined = pool + fresh
    selected, picks = cheapest(combined,mix,groups,pad)
    cost = selected['cost']
    new_only, _ = old.lab.i.unique_to(fresh,pool)
    sep = cheapest(pool+new_only,mix,groups,pad)
    own = cheapest(fresh,mix,groups,pad)
    report = dict(original=before[0] if before else None, selected=selected,
                  independent_additions_only=sep[0] if sep else None,
                  eco_alone=own[0] if own else None,
                  baseline={k:score(mix,groups,v,cost) for k,v in books.items()},
                  stress={k:score(mix,groups,v,cost,LOSS,EXTRA) for k,v in books.items()},
                  drop1=adverse_labels(wax,bids,groups,mix,cost,1),
                  drop2=adverse_labels(wax,bids,groups,mix,cost,2))
    if own:
        report['eco_only_stress'] = score(mix,groups,books['eco'],own[0]['cost'],LOSS,EXTRA)
    report['reprice'] = {}
    for key in ('pool','separate'):
        q = report['stress'][key]
        if not q['eligible'] or q['net'][2] is None:
            continue
        b,c,d = q['net']
        budgets = [cost+min(b-1,c-old.TOL),cost+min(b-1,c-old.TOL,d)]
        entry = dict(max_bill=budgets)
        for slots in (1,2):
            for target in ((None,'ECO') if detailed else (None,)):
                limits = []
                for cap in budgets:
                    if cost <= cap:
                        limits.append(dict(state='no discount needed'))
                    else:
                        limits.append(reverse(combined,mix,groups,pad,slots,cap,target))
                entry[(target or 'any')+str(slots)] = limits
        report['reprice'][key] = entry
    if not detailed:
        return report
    replacements = []
    for unit in picks:
        run = cheapest([x for x in combined if not x.overlaps(unit)],mix,groups,pad)
        replacements.append(None if not run else run[0]['cost']-cost)
    report['worst_replacement_cost_increase'] = (None if None in replacements
                                                  else max(replacements))
    report['fx_stress'] = {}
    for dx in (.01,.02,.03,.05):
        # Adverse on both sides: higher funding cost and lower cash received.
        from dataclasses import replace
        repriced = [replace(x,face=x.face*(1+dx),face_usd=x.face_usd*(1+dx))
                    for x in fresh]
        adj = cheapest(pool+repriced,mix,groups,pad)[0]
        report['fx_stress'][str(dx)] = score(mix,groups,book(wax,bids,'pool',shock=dx),
                                             adj['cost'],LOSS,EXTRA)
    return report



def relaxed_bill(rows,mix,slots,cut,base):
    """Exact relaxation without float or mirror constraints. Cheapest k
    per collection suffice by exchange. Discount the largest in that set.
    """
    costs = []
    for group,count in mix.items():
        cheapest_group = sorted(T.pay(x) for x in rows if x.group == group)[:count]
        if len(cheapest_group) < count:
            return math.inf
        costs.extend(cheapest_group)
    costs.sort(reverse=True)
    return sum(costs[:slots])*(1-cut)+sum(costs[slots:])*(1-base)


def opportunity(pool, choices, groups, books, pad, slots, base, cut=.20):
    """Optimize guarded margins after hypothetical discounts on a common
    basket per target. A relaxed upper bound avoids unnecessary refits.
    """
    if slots not in (1,2) or not 0 <= base <= cut < 1:
        raise ValueError('reprice rule')
    modes = ('pool','separate')
    candidates = []
    for mix in universe(choices):
        if len(mix) == 1:
            continue
        lower = relaxed_bill(pool,mix,slots,cut,base)
        if not math.isfinite(lower):
            continue
        limits = {}
        for k in modes:
            s = score(mix,groups,books[k],lower,LOSS,EXTRA)
            if not s['eligible'] or s['net'][2] is None:
                continue
            two,three,four = s['net']
            for rank in (3,4):
                limits[k+str(rank)] = min(two-1.,three-old.TOL,
                                          four if rank == 4 else math.inf)
        if limits:
            candidates.append((max(limits.values()),mix,limits,lower))
    leaders = {}
    solved = 0
    for _,mix,limits,lower in sorted(candidates,key=lambda a:-a[0]):
        if all(k in leaders and leaders[k]['margin'] >= val+1.e-8
               for k,val in limits.items()):
            continue
        solved += 1
        fit = cheapest(pool,mix,groups,pad,slots,1-(1-cut)/(1-base))
        if not fit:
            continue
        z,picks = fit
        cost = z['cost']*(1-base)
        if cost < lower-1e-7:
            raise ArithmeticError('invalid relaxation')
        for key,val in limits.items():
            margin = val+lower-cost
            if key in leaders and leaders[key]['margin'] >= margin:
                continue
            r = score(mix,groups,books[key[:-1]],cost,LOSS,EXTRA)
            leaders[key] = dict(mix=mix, margin=margin, net=r['net'], cost=cost,
                        hypothetical=z['special'], face=z['special_face'],
                        rest_face=sum(x.face_usd for x in picks[:-slots]), room=z['room'])
    return dict(slots=slots,cut=cut,other_eight_or_nine=base,
                eligible_mixes=len(candidates), optimized=solved, best=leaders)



def quote_gate(mix, groups, wax, bids, original, pool, pad, slots, base):
    """Re-fit at a fixed hypothetical cut. Use only ECO exits for the
    independent test. Drop one display group across all outcomes at once.
    Report break-even spend on the observed basket, not a transferable cap.
    """
    cut = .2
    plan, chosen = cheapest(pool,mix,groups,pad,slots,(cut-base)/(1-base))
    new_cost = plan['cost']*(1-base)
    subs = chosen[-slots:]
    other = chosen[:-slots]
    if abs(new_cost-sum(T.pay(x) for x in other)*(1-base)
           -sum(T.pay(x) for x in subs)*(1-cut)) > 1e-6:
        raise ArithmeticError('overlapping discounts')
    w = probabilities(mix,groups)
    labels = {k for n in w for k in bids[n]}

    def run(drop):
        return score(mix,groups,book(wax,bids,'eco',drop),new_cost,LOSS,EXTRA)
    def caps(z):
        if not z['eligible'] or any(x is None for x in z['net']):
            return None
        b,c,d = z['net']
        return [new_cost+min(b-1,c-old.TOL),new_cost+min(b-1,c-old.TOL,d)]
    status = run(())
    checks = [run((k,)) for k in sorted(labels)]
    worst = [min(a['net'][j] for a in checks) if all(
             a['net'][j] is not None for a in checks) else None for j in (1,2)]
    limits = [caps(z) for z in [status]+checks]
    robust = (None if None in limits else [min(x[j] for x in limits) for j in (0,1)])
    rest = sum(T.pay(x) for x in other)
    special = sum(T.pay(x) for x in subs)
    def needed(bounds):
        # Keep the selected one or two tickets at a hypothetical 20% off.
        if not bounds:
            return None
        return [max(0.,1-(q-special*(1-cut))/rest) for q in bounds]
    def pair_limit(bounds):
        if not bounds:
            return None
        return [math.floor(100*(q-rest*(1-base))/rev.RATE)/100 for q in bounds]
    observed = cheapest(original,mix,groups,pad)[0]
    actual = cheapest(pool,mix,groups,pad)[0]
    return dict(mix=mix, slots=slots, other_cut=base, hypothetical_cost=new_cost,
                special=plan['special'], special_face=plan['special_face'],
                others_face=rest/rev.RATE, room=plan['room'], before=observed['cost'],
                observed_ask_cost=actual['cost'], actual_eco_stress=score(
                    mix,groups,book(wax,bids,'eco'),actual['cost'],LOSS,EXTRA),
                conditional_eco_only=status, removals=len(labels),
                still3=sum(z['ok3'] for z in checks), still4=sum(z['ok4'] for z in checks),
                worst34=worst, all_caps=robust, normal_caps=limits[0],
                needed_other_cut=needed(limits[0]), robust_other_cut=needed(robust),
                special_cap=pair_limit(limits[0]), robust_special_cap=pair_limit(robust))


def analyze(choices,wax,rows,old_panel,fresh,mix,pad):
    groups = old.s.groups(wax)
    titles = {n for g in choices for n in groups[g][2]}
    if not set(wax) == set(rows) == titles:
        raise ValueError('exact title coverage')
    bids, stats = prepare(rows)
    books = {key:book(wax,bids,key) for key in MODES}
    new, overlap = old.lab.i.unique_to(fresh,old_panel)
    shared = Counter(x.title for x in fresh if any(y.overlaps(x) for y in old_panel))
    main = focus(old_panel,fresh,mix,groups,pad,wax,bids,books)
    search = sweep(old_panel+fresh,choices,groups,books,pad)
    out = dict(orders=stats, comparison=overlap, same_wear=dict(shared),
               raw_additions=dict(Counter(x.title for x in new)),
               main=main, search=search)
    out['simulations'] = [opportunity(old_panel+fresh,choices,groups,books,pad,slots,base)
                          for slots,base in ((1,0.),(2,0.),(1,.06),(2,.04),(2,.06))]
    winner = search['modes']['pool']['best3']
    if winner and winner['mix'] != mix:
        out['best_mix'] = winner['mix']
        out['alternative'] = focus(old_panel,fresh,winner['mix'],groups,pad,
                                   wax,bids,books,False)
    if choices == G4:
        out['check_single_venue'] = []
        for x in out['simulations'][2:]:
            best = x['best'].get('separate4')
            if best:
                out['check_single_venue'].append(quote_gate(best['mix'], groups, wax,
                    bids, old_panel, old_panel+fresh, pad, x['slots'],x['other_eight_or_nine']))
        out['check_single_venue'].append(quote_gate(mix,groups,wax,bids,old_panel,
                                                     old_panel+fresh,pad,2,.06))
    if choices == G2:
        # Same weights as 7+3 legacy engine. Check independently.
        first, chosen = cheapest(old_panel+fresh,mix,groups,pad)
        for key in MODES:
            check = old.evaluate(books[key],first['cost'],7,LOSS,EXTRA)
            if check['net'] != main['stress'][key]['net']:
                raise ArithmeticError('legacy mismatch')
        remaining = [x for x in old_panel+fresh if not any(x.overlaps(y) for y in chosen)]
        second = cheapest(remaining,mix,groups,pad)[0]
        out['second'] = dict(cost=second['cost'],
           repeat={i:old.two_contracts(books['pool'],first['cost'],second['cost'],i,LOSS,EXTRA)
                   for i in (3,4)})
        only = {n:(bids[n] if n == old.A else {}) for n in wax}
        out['only_eco_wildfire'] = score(mix,groups,book(wax,only,'pool'),
                                          first['cost'],LOSS,EXTRA)
        # Miscounting demand as independent orders is a negative control only.
        wrong = {n:sorted([(eco_net(p),'ECO') for _,q,p,cond in v if not cond
                           for _ in range(q)],reverse=True) for n,v in rows.items()}
        out['invalid_count_by_units'] = score(mix,groups,wrong,first['cost'])
        out['eco_without_fixed_reserve'] = score(
            mix,groups,{n:[(p+1,k) for p,k in a] for n,a in books['eco'].items()},
            first['cost'])
    return out


def run(root, pulse, depth, first16, second16, first73, second73, asks, eco):
    schema, groups = old.lab.scope(root)
    book0 = old.s.rv.validate(depth,True)
    _,_,recent,stats = rev.audit.prepare(pulse)
    if stats['extra'] != 0:
        raise ValueError('study uses fixed zero extra before stress')
    worse = rev.audit.adverse(recent,book0)
    native16 = {n:worse[n] for g,v in old.s.groups(worse).items() if g in G4 for n in v[2]}
    native73 = {n:book0[n] for n in old.NAMES}
    if set(eco) != set(native16) | set(native73):
        raise ValueError('incomplete or out of scope')
    p16 = rev.intersection(*[rev.read_panel(a,groups,schema)[0]
                             for a in (first16,second16)])[1]
    p73 = old.intersect(first73,second73,groups,schema)[0]
    incoming = old.v.intake([[n,f,p/FX,t] for n,f,p,t in asks],groups,schema,{'ECO'})
    if any(x.group not in G4+G2 for x in incoming):
        raise ValueError('outside six series')
    out = dict(state='asynchronous public indications, never a trade signal',
               cny_per_usd=FX, reserve_usd=1, stress=[LOSS,EXTRA])
    for label, choices, history, panel, mix, pad in (
            ('1612',G4,native16,p16,rev.MIX,0.),
            ('73',G2,native73,p73,{G2[0]:7,G2[1]:3},.002)):
        out[label] = analyze(choices,history,{n:eco[n] for n in history},panel,
                             [x for x in incoming if x.group in choices],mix,pad)
    return rev.audit.rounded(out)


if __name__ == '__main__':
    if len(sys.argv) != 10:
        raise SystemExit('ARCHIVE PULSE DEPTH FIRST16 SECOND16 FIRST73 SECOND73 ASKS ECO')
    def read(f):
        return json.loads(Path(f).read_text(encoding='utf-8-sig'))
    def lines(f):
        return [json.loads(v) for v in Path(f).read_text(encoding='utf-8-sig').splitlines() if v]
    root, pulse, depth, first, second, a, b, asks, eco = sys.argv[1:]
    data = run(root,read(pulse),read(depth),lines(first),lines(second),
               read(a),read(b),read(asks),read(eco))
    print(json.dumps(data,ensure_ascii=False,allow_nan=False,indent=2))
