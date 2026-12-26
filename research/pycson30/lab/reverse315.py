"""Offline exit-led screen. A depth-only file can set budgets, never verify a basket.
An independent double observation is solved from its own quotes only.
"""
from collections import Counter
from dataclasses import replace
from datetime import datetime
from functools import lru_cache
from pathlib import Path
import argparse
import json
import math

import discover315 as ds
import independent as ind
import engine315 as app
import collect315 as io315

L, C = ds.cs.l, ds.C
FILL = {'Glove': 6, 'Dreams & Nightmares': 3, 'Snakebite': 1}
ROUTES = {code: app.profile(code) for code in io315.NEW}
GROUPS = {g for p in ROUTES.values() for g in p['allocation']}
OUTPUTS = {n: v for p in ROUTES.values() for n, v in p['outputs'].items()}


def validate(d, depth=False):
    if d['format'] != 'check315':
        raise ValueError('format')
    if depth:
        if d['kind'] != 'exits' or d['code'] != 'depth' or 'rows' in d:
            raise ValueError('expected depth-only snapshot')
        titles = OUTPUTS
    else:
        if d['kind'] != 'double' or d['code'] not in ROUTES or d['reason'] != 'checked':
            raise ValueError('a complete two-pass observation is required')
        titles = ROUTES[d['code']]['outputs']
        app.amount(d['extra'])
        if d['market_calls'] not in (0, 2) or (not d['market_calls'] and
                                             any(x[1] != 'W' for x in d['rows'])):
            raise ValueError('market coverage')
    start = datetime.fromisoformat(d['started'])
    t = d['pass_seconds']
    if start.tzinfo is None or t[0] != 0 or not all(math.isfinite(x) for x in t):
        raise ValueError('clock')
    io315.w.aligned([start.timestamp() + x for x in t], [])
    if app.amount(d['elapsed']) + 2 < t[-1]:
        raise ValueError('elapsed')
    for key in ('book', 'known'):
        if set(d[key]) != titles.keys() or any(type(v) != list or len(v)>5 for v in d[key].values()):
            raise ValueError('coverage')
        app.ladder({'outputs': titles}, d[key])
    for title, named in d['known'].items():
        all_orders = d['book'][title]
        if len(named)>len(all_orders) or any(x>y for x,y in zip(named,all_orders)):
            raise ValueError('distinct order bound')
    return d['book']


def exits(titles):
    ex = {}
    for title, (g, a, b, k) in titles.items():
        ex.setdefault(g, []).append((title.rsplit(' (', 1)[0], a, b))
    if set(ex) & set(ds.OMIT):
        raise ValueError('excluded family')
    return ex


def brief(r, extra=0.):
    """Aggregate only. Keep raw orders and asset details out of the public record."""
    if r is None:
        return None
    net = r['net']
    proceeds = net[2]+r['cost']
    return dict(mix=r['mix'], inputs=r['inputs'], mean=r['mean'], amount=r['ask'],
                cost=r['cost'], net=net, peak=r['peak'], third_return=proceeds,
                single_site_goal=app.budget_for({}, 'W', proceeds+1, extra),
                single_site_even=app.budget_for({}, 'W', proceeds, extra),
                gate=app.classify(net, r['floor']>=12, r['peak']))


def pair(groups, select):
    """Maximize the weaker guarded score of two series-disjoint routes.
    If the two optima share g, every disjoint pair omits g on one side.
    A parent's best score bounds every subset. Discard symmetric branches.
    """
    pick = lru_cache(None)(select)
    seen, best = set(), -math.inf
    result = None

    def visit(s, t):
        nonlocal result, best
        key = frozenset((s, t))
        if key in seen:
            return
        seen.add(key)
        a = pick(s)
        if not a or a['score'] <= best:
            return
        b = pick(t)
        if not b or b['score'] <= best:
            return
        conflict = a['mix'].keys() & b['mix'].keys()
        if not conflict:
            best = min(a['score'], b['score'])
            result = a, b
            return
        g = max(sorted(conflict), key=lambda k:a['mix'][k]+b['mix'][k])
        if g not in s or g not in t:
            raise ArithmeticError('forbidden series')
        visit(s-{g}, t)
        visit(s, t-{g})

    visit(frozenset(groups), frozenset(groups))
    return result, pick.cache_info().misses


def observation(d):
    """Local 3.15 complete report. Compare the original, 6/3/1 and free allocations.
    No historical quotes, simulated arrivals, or external depth panel are accepted.
    """
    book = validate(d)
    code = d['code']
    eng = app.Engine(code, d['rows'])
    ex = exits(eng.p['outputs'])
    rate = replace(C, fixed=C.fixed+d['extra'])
    pools = {}
    for site in ('W', 'Market'):
        pools[site] = [L.ro.Row(eng.p['inputs'][n][0], (n,r.raw,site), r.price/1000, r.norm/app.UNIT)
                       for n in eng.names for r in eng.opts[site,n]]
    if all(pools.values()):
        pools['mixed'] = pools['W'] + pools['Market']

    def solve(quotes, allocation=None, without=(), strict=False):
        best = None
        for site, items in pools.items():
            if len(items)<10:
                continue
            r = L.solve(items, ex, quotes, 3, strict, without=without, allocation=allocation,
                        mixed=site=='mixed', basis=rate, max_per=10, detail=True)
            if r and (not best or r['score'] > best['score']):
                best = dict(r, venue=site)
        if not best:
            return None
        result = dict(brief(best, d['extra']), venue=best['venue'])
        if quotes is d['known']:
            # Also require the concentration cap on the SAME recipe under
            # the headline ladder. Anonymous bids can change the weights.
            parts = [q*book[t][2] for t,(q,_) in best['depth'].items()]
            result['headline_peak'] = max(parts)/sum(parts)
        return result

    out = dict(evidence='two_pass_sample', code=code, unique=eng.unique,
               original=solve(book, eng.p['allocation']), best_third=solve(book),
               guarded=solve(book, strict=True), distinct_guarded=solve(d['known'], strict=True))
    if code == 'fowl':
        best = out['best_third']
        reduced = (solve(book, without=('Breakout',))
                   if best and 'Breakout' in best['mix'] else best)
        out['no_breakout'] = reduced
        out['six_three_one'] = (solve(book, FILL)
                                if reduced and reduced['mix'] != FILL else reduced)
    # Even a passing observation is a candidate for review, never a fill.
    named = out['distinct_guarded']
    out['eligible_for_review'] = bool(named and named['gate']=='review' and named['headline_peak']<=.45)
    return out


def pools(root, batch):
    rows, schema, _, limits = ds.prepare(root, batch, 'Cla_ST')
    ex = exits(OUTPUTS)
    if any(set(schema[g]) != set(v) for g,v in ex.items()):
        raise ValueError('incompatible archive schema')
    by = {g:rows[g] for g in ex}
    data = {}
    for site, price in [('W', lambda a,b:a), ('Market', lambda a,b:b), ('pooled',min)]:
        data[site] = [L.ro.Row(g, (name,i), price(a,b), w)
                      for g,seq in by.items() for i,(a,b,w,name) in enumerate(seq)
                      if math.isfinite(price(a,b))]
    return data, by, ex, limits


def panel(root, batch, book):
    data, _, ex, _ = pools(root, batch)
    results = {site:ind.pick((items, ex, book)) for site,items in data.items()}
    if not all(results.values()):
        raise ValueError('empty reference')
    # With identical funding assumptions any two-site basket pays another site fee.
    # If the resulting bound loses to either single site there is no need to enumerate splits.
    upper = results['pooled']['net'][2] - C.site
    return dict(counts={s:len(v) for s,v in data.items()},
                single={s:brief(results[s]) for s in ('W','Market')},
                two_site_upper=upper, split_pruned=upper < max(results[s]['net'][2] for s in ('W','Market')))


def outside(root):
    """Different families only. Use historical first bids solely for rejection."""
    out = {}
    for tier in ds.cs.s.ab.GROUPS:
        rows, schema, bids = ds.cs.load(root, 'D', tier)
        rows = {g:v for g,v in rows.items() if g not in GROUPS and g not in ds.OMIT}
        schema = {g:v for g,v in schema.items() if g in rows}
        bids = {n:q for n,q in bids.items() if q and q[0]*.9506*.98>=12}
        pool = dict(ds.cs.prices(rows, 'pooled_bound'))
        bands = list(ds.cs.envelopes(pool,schema,bids,C,max_per=10,target=-1))
        check = [w for w in bands if w['cap']>=-1]
        hits = [ds.cs.resolve(rows,pool,bids,w,C) for w in check]
        out[tier] = dict(bands=len(bands), checked=len(check),
                         possible=sum(x is not None for x in hits))
    return out


def stress(data, rows):
    """Independence and decline thresholds. These are scenarios only."""
    items, ex, book = data
    thresholds = {}
    for label, omit in [('without_breakout', {'Breakout'}),
                        ('without_glove_dreams', {'Glove', 'Dreams & Nightmares'})]:
        part = ([v for v in items if v.group not in omit],
                {g:x for g,x in ex.items() if g not in omit}, book)
        thresholds[label] = ind.solve_cut(part, 2, True, .42)
    # At most two additional units, each from a grade and 0.01-wide normalized
    # bin with real support. Existence of the exact cheap wear is not required
    # in this upper screen. A positive bound never implies availability.
    offered = ds.supported(rows)
    mat = ds.build(rows, offered)
    q3 = {k:[v[2]] for k,v in book.items() if len(v)>=3 and v[2]*.9506*.98>=12}
    test = ds.scan(mat, rows, ex, q3, offered, 2, .90, -1., peak=.45)
    return dict(cuts=thresholds, nearby_ten_percent_upper=test['upper'])


def reference(root, d):
    """Budget comparison, with four separate archived price vectors. Never a live quote."""
    import replay315
    book = validate(d, True)
    coverage = Counter(len(v) for v in book.values())
    metrics = io315.exit_metrics(d)
    report = dict(evidence='cross_time_budget_only', eligible_for_review=False,
                  order_counts=dict(coverage), distinct_covered=sum(len(q)>=3 for q in d['known'].values()),
                  profiles={c:metrics[c]['returns'] for c in ROUTES})
    report['panels'] = {b:panel(root,b,book) for b in 'ABCD'}
    hist, rows, ex, limits = pools(root, 'D')
    data = (hist['W'], ex, book)

    def best(allowed):
        return ind.pick((data[0],{g:v for g,v in ex.items() if g in allowed},book),strict=True)

    result, count = pair(ex, best)
    report['disjoint'] = dict(subsets=count, pair=[brief(v) for v in result] if result else [])
    report['without_glove'] = brief(best(GROUPS-{'Glove'}))
    report['without_B'] = brief(best(GROUPS-ROUTES['fowl']['allocation'].keys()))
    # Compare the original B menu against the free solver on the same inventory.
    # Same four inputs, same W prices, same output quotes.
    rows4 = [x for x in replay315.data(root,'fowl','D')['rows'] if x[1]=='W']
    book4 = {t:book[t] for t in ROUTES['fowl']['outputs']}
    for tag, flex in [('fixed',False),('neighbors',True)]:
        r = app.Engine('fowl', rows4, flex=flex).quote(book4)['q3']
        report[tag] = {k:r[k] for k in ('mix','net','cost','mean')} if r else None
    report['outside'] = outside(root)
    # Projection onto third orders. These are upper tests for hypothetical new arrivals.
    # For rejection we relax both site funding and the existence of matching floats.
    q3 = {k:[v[2]] for k,v in book.items() if len(v)>=3 and v[2]*.9506*.98>=12}
    bounds = {}
    for mode, offers in [('grade',ds.sources(rows,limits,0)), ('nearby',ds.supported(rows))]:
        mat = ds.build(rows, offers)
        for n in (1,2):
            trial = ds.scan(mat, rows, ex, q3, offers, n, 1., -1., peak=.45)
            bounds[f'{mode}_{n}'] = dict(possible=bool(trial['relaxed_witness']),
                                        checked=trial['checked'], bands=trial['bands'],
                                        upper=trial['upper'])
    report['new_at_reference_floor'] = bounds
    report['stress'] = stress(data, rows)
    # Counterfactual repricing of distinct observed W items, no free change of wear.
    report['cuts'] = {}
    for n in (1,2):
        for goal in (-1,0):
            hit = ind.solve_cut(data, n, goal==0, .45, goal=goal)
            report['cuts'][f'{n}_to_{goal}'] = hit
    report['two_price_tests'] = {}
    for f in (.20,.25):
        r = ind.pick(data, 2, f, strict=True)
        if r:
            report['two_price_tests'][str(f)] = dict(original_total=r['ask'], mix=r['mix'],
                inputs=r['inputs'], discounted=r['discounted'], net=r['net'], cost=r['cost'])
    return report


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('sample', type=Path)
    cli.add_argument('--archive-dir', type=Path, help='budget screening with an exits file only')
    args = cli.parse_args()
    d = json.loads(args.sample.read_text(encoding='utf-8-sig'))
    ans = reference(args.archive_dir, d) if args.archive_dir else observation(d)
    print(json.dumps(ans, ensure_ascii=False, allow_nan=False, indent=2))


if __name__ == '__main__':
    main()
