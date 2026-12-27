"""Offline opportunity triage. Prices on historical sales are counterfactual
replacements, not inventory. No endpoints, credentials or trading actions.
"""
from collections import Counter
from datetime import date
from itertools import product
import json
from pathlib import Path
import sys

import numpy as np
from scipy.sparse import coo_matrix, vstack

import reverse82 as a

e, c, r = a.e, a.c, a.r
ASOF = date(2026, 12, 27)
ORDER = tuple(r.s.EX)
CASH = {'Land', 'LIS', 'Bandit', 'Baltic', 'Trackly'}


def select_book(eco, wax):
    """Fix ONE venue per output using its fifth net bid. Never splice ranks."""
    book = dict(eco)
    for name, line in wax.items():
        other = book.get(name, ())
        if len(line) >= 5 and (len(other) < 5 or line[4][0] > other[4][0]):
            book[name] = line
    return book


def risk_budget(mix, bands, gate, book):
    # After one group exits per product, Q4 is the original fifth row.
    # Find the largest all-in bill with >=50% probability of breaking even.
    w = e.probabilities(mix, bands)
    values = {n: book[n][4][0]*(1-e.LOSS)-e.EXTRA for n in w}
    reached = 0
    for name in sorted(values, key=values.get, reverse=True):
        reached += round(w[name]*20)
        if reached >= 10:
            median = values[name]
            break
    return dict(**gate, safe=min(gate['cap4'], median)/1.01, probability=w, outcomes=values)


def options(book):
    mask = {n: [100.]*len(row) for n, row in book.items() if len(row) >= 5}
    bands = {g: [(lo, hi, results[g]) for lo, hi, results in r.s.rv.L.windows(
        {g:r.s.EX[g]}, mask, 3, True, allow_single=True)] for g in ORDER}
    for mix in e.universe(ORDER):
        if len(mix) < 2:
            continue
        for pieces in product(*(bands[g] for g in mix)):
            if max(b[0] for b in pieces) >= min(b[1] for b in pieces):
                continue
            gs = dict(zip(mix, pieces))
            gate = a.gate(mix, gs, book)
            if gate:
                yield mix, gs, risk_budget(mix, gs, gate, book)


def parse_sales(records, groups, schema, last_days):
    """Deduplicate identical evidence. Keep the same float on different
    dates as competing observations, with one shared inventory constraint.
    """
    if type(last_days) is not int or not 1 <= last_days <= ASOF.day:
        raise ValueError('December window')
    unique = {}
    for title, raw, usd, site, day in records:
        when = date.fromisoformat(day)
        if when > ASOF or site != 'CSFloat':
            raise ValueError('unusable sale')
        if (ASOF-when).days >= last_days:
            continue
        x, = e.old.v.intake([[title,raw,usd,site]],groups,schema,{'CSFloat'})
        unique[title, raw, usd, when] = x, when
    return list(unique.values())


class Replay(c.Panel):
    """Shared wear, rank and identity constraints for 0 to 10 sales.
    The day cuts act on sales only. Asks have no synchrony guarantee.
    """
    def __init__(self, asks, sales, span=6, end=None):
        if (not asks and not sales) or type(span) is not int or span < 0:
            raise ValueError('empty pool or bad span')
        hist = [x for x, day in sales]
        if (any(x.source == 'CSFloat' for x in asks)
                or any(x.source != 'CSFloat' for x in hist)
                or any(type(day) is not date or day > ASOF for x,day in sales)):
            raise ValueError('sale/ask mismatch')
        super().__init__(list(asks)+hist, 'eco_samples', prices={})
        self.n = n = len(asks)
        self.days = {id(x):day for x,day in sales}
        if len(self.days) != len(sales):
            raise ValueError('duplicate object')
        self.span = span
        if end is not None and (type(end) is not date or end>ASOF or
                                any(not 0 <= (end-day).days <= span for x,day in sales)):
            raise ValueError('invalid calendar block')
        self.mark = [c.cost_at(x.face_usd,(end-day).days if end else 0)/r.RATE
                     for x,day in sales]
        self.equivalent = {id(x):v for (x,_),v in zip(sales,self.mark)}
        mat = self.matrix.tolil()
        mat[len(self.groups), n:] = 1.
        # For each possible earlier day, one sale
        # that day + any sale after its window is invalid. Use pair cuts
        # instead of limiting the total number of sales on the same day.
        pairs = [(n+i,n+j) for i,(_,d) in enumerate(sales)
                 for j,(_,f) in enumerate(sales[:i]) if abs((d-f).days) > span]
        if pairs:
            ii = np.repeat(np.arange(len(pairs)),2)
            cuts = coo_matrix((np.ones(len(ii)),(ii,np.asarray(pairs).ravel())),
                              shape=(len(pairs),len(self.seq)))
            self.matrix = vstack([mat,cuts],format='csc')
            self.lb.extend([0.]*len(pairs))
            self.ub.extend([1.]*len(pairs))
        else:
            self.matrix = mat.tocsc()
        self.reprice(1.)

    def reprice(self, fraction):
        if not 0 < fraction <= 1:
            raise ValueError('ordinary-price fraction')
        if hasattr(self,'priced'):
            del self.priced
        self.fraction = fraction
        self.face = [x.face_usd*fraction for x in self.seq[:self.n]] + self.mark
        self.cost = [v*r.RATE for v in self.face]
        self.floor = {g:min(v for x,v in zip(self.seq,self.cost) if x.group==g)
                      for g in self.groups}

    def search(self, opts, k, goals=('cap3','cap4','safe')):
        if type(k) is not int or not 0 <= k <= 10:
            raise ValueError('up to ten historical sales')
        self.selected = {}
        order = []
        for mix, gs, gate in opts:
            floor = self.lower_cost(mix,gs,k)
            if np.isfinite(floor):
                order.append((floor,mix,gs,gate))
        leaders = {}
        for floor,mix,gs,gate in sorted(order,key=lambda t:t[0]-t[3][goals[0]]):
            if all(j in leaders and gate[j]-floor < leaders[j]['margin']-1e-7 for j in goals):
                continue
            z = self.solve(mix,gs,k)
            if not z:
                continue
            detail, items = z
            total = detail['cost']
            days = [self.days[id(x)] for x in items if id(x) in self.days]
            ordinary = sum(x.face_usd for x in items if id(x) not in self.days)*r.RATE
            anchor = sum(self.equivalent[id(x)] for x in items if id(x) in self.days)*r.RATE
            if (len(days) != detail['fills'] or (days and (max(days)-min(days)).days > self.span)
                    or abs(ordinary*self.fraction + anchor - total) > 1e-6 or total < floor-1e-6):
                raise ArithmeticError('invalid basket')
            losses = sum(w for n,w in gate['probability'].items()
                         if gate['outcomes'][n] < total-1e-8)
            for j in goals:
                margin = gate[j]-total
                if j in leaders and leaders[j]['margin'] >= margin:
                    continue
                self.selected[j] = {id(x) for x in items}
                leaders[j] = dict(margin=margin,mix=mix,ordinary_basis=ordinary,
                    cost=total,fraction=self.fraction,filled_in_replay=len(days),
                    separation_days=(max(days)-min(days)).days if days else None,
                    historical=dict(detail['bid_templates']),remaining=detail['remaining'],
                    net=[v-total for v in gate['worst']],probability_loss4=losses,
                    max_share=gate['peak'],mean_range=detail['mean_range'])
        return leaders

    def required_cut(self, opts, k, goal, initial):
        """Best uniform reduction on ordinary inputs when sale prices stay
        fixed. Optimise again at every root until the global envelope is zero.
        """
        if abs(initial['fraction']-1.)>1e-9:
            raise ValueError('unmodified starting point required')
        winner = initial
        for _ in range(32):
            if abs(winner['margin']) < 1e-7 or (winner['fraction']==1. and winner['margin']>0):
                return dict(cut=1.-winner['fraction'],at_limit=winner)
            f = winner['fraction']+winner['margin']/winner['ordinary_basis']
            if f <= 0:
                # The current anchors alone may cost too much. Try the
                # no-history alternative before declaring infeasibility.
                self.reprice(1.)
                base = self.search(opts,0,(goal,))[goal]
                f = 1.+base['margin']/base['ordinary_basis']
                if f <= 0:
                    raise ValueError('no positive budget for ordinary inputs')
            self.reprice(min(1.,f))
            winner = self.search(opts,k,(goal,))[goal]
        raise ArithmeticError('unresolved break-even point')


def ideal_slots(panel, opts, slots, min_sum=0.):
    """Upper limit on the combined face price of one or two new items.
    Free normalised wear, subject to a minimum sum. Relax the identity
    of new entries, retaining all conflicts in the other eight or nine.
    """
    k = len(slots)
    if k not in (1,2) or not 0 <= min_sum <= k:
        raise ValueError('anchor count or minimum wear')
    candidates = []
    for m,b,gate in opts:
        if Counter(slots)-Counter(m):
            continue
        need = Counter(m)
        need.subtract(slots)
        need = +need
        if any(g not in panel.prefix or v >= len(panel.prefix[g]) for g,v in need.items()):
            continue
        lo,hi = 10*max(z[0] for z in b.values()),10*min(z[1] for z in b.values())
        # Relax overlap with the new units and their wear. These are upper
        # bounds even when no physical item could hit the optimum.
        d = sum(panel.prefix[g][v] for g,v in need.items())
        bound = float(max(d-panel.lam*np.where(panel.lam>=0,hi-min_sum,lo-k)))
        candidates.append((bound,need,lo,hi,gate,m))
    top = {}
    for floor,need,lo,hi,g,m in sorted(candidates,key=lambda v:v[0]-v[4]['cap4']):
        if all(key in top and g[key]-floor < top[key]['max_all_in']-1e-7
               for key in ('cap3','cap4')):
            continue
        result = panel.fit((need,lo-k,hi-min_sum,floor))
        if not result:
            continue
        z, items = result
        left = max(min_sum,lo-10*z['mean_range'][0])
        right = min(float(k),hi-10*z['mean_range'][1])
        for key in ('cap3','cap4'):
            amount = g[key]-z['cost']
            if key not in top or amount > top[key]['max_all_in']:
                top[key] = dict(max_all_in=amount, max_face=amount/r.RATE,
                                mix=m, interval_possible=left<right)
    return top


def ideal_one(panel,opts,group):
    return ideal_slots(panel,opts,(group,))


def wear_ceiling(panel, opts, pair, face):
    """Necessary upper bound on the pair's normalised wear sum.

    Fix its combined price and minimise the remaining eight's wear.
    Ignore collisions with the two arrivals and relax the lower wear edge.
    A value below the ceiling alone does not imply that the pair will fit.
    """
    if len(pair)!=2 or not 0 < face < 1e6 or panel.k:
        raise ValueError('need two incoming prices and an empty reservation')
    p = panel.p
    n = len(p.groups)
    basis = vstack([p.matrix[:n+1],p.matrix[n+3:],coo_matrix([p.cost])],format='csc')
    objective = np.array([x.wear+x.uncertainty for x in p.seq])
    best = None
    for m,b,gate in opts:
        if Counter(pair)-Counter(m):
            continue
        need = +(Counter(m)-Counter(pair))
        room = gate['cap4']-face*r.RATE
        if any(g not in panel.prefix or c >= len(panel.prefix[g]) for g,c in need.items()):
            continue
        # Lower cost bound without identity restrictions.
        floor = sum(panel.prefix[g][v] for g,v in need.items())
        if float(floor[panel.lam==0][0]) > room+1e-7:
            continue
        counts = [need[g] for g in p.groups]
        lower = counts+[0]+p.lb[n+3:]+[-np.inf]
        upper = counts+[0]+p.ub[n+3:]+[room]
        z = e.milp(objective, integrality=1, bounds=e.Bounds(0,1),
                   constraints=e.LinearConstraint(basis,lower,upper),options={'mip_rel_gap':0.})
        if z.status==2:
            continue
        if not z.success or abs(z.fun-z.mip_dual_bound)>1e-6:
            raise ArithmeticError('unresolved wear bound')
        picked = [x for x,v in zip(p.seq,z.x) if v>.5]
        if (Counter(x.group for x in picked)!=need or list(e.old.s.conflicts(picked))
            or sum(x.face_usd*r.RATE for x in picked)>room+1e-6):
            raise ArithmeticError('invalid eight')
        limit = 10*min(x[1] for x in b.values())-z.mip_dual_bound
        if best is None or best['upper'] < limit:
            best = dict(upper=float(limit),mix=m)
    return best


def pair_filter(panel,opts,sales):
    """Admissible price screen followed by an optimistic wear screen.

    Only reject pairs. A pair passing both stages still needs an exact fit.
    The free items can take any allowed wear, and the residual basket
    can even reuse their mirrors. Never use this as an executable quote.
    """
    from itertools import combinations, combinations_with_replacement
    observed = {}
    for (x,day),(y,day2) in combinations(sales,2):
        if abs((day-day2).days)>6 or x.overlaps(y):
            continue
        key = tuple(sorted((x.group,y.group)))
        observed.setdefault(key,[]).append((x.face_usd+y.face_usd,
                        x.wear+y.wear-x.uncertainty-y.uncertainty))
    stats = []
    for pair in combinations_with_replacement(sorted(panel.prefix),2):
        limits = ideal_slots(panel,opts,pair)
        samples = observed.get(pair,[])
        rec = dict(groups=pair, pairs=len(samples), ceilings=limits)
        stats.append(rec)
        if not samples:
            continue
        rec['cheapest'] = min(samples)[0]
        if not limits:
            continue
        for key in ('cap3','cap4'):
            matched = [(p,w) for p,w in samples if p<=limits[key]['max_face']+1e-7]
            result = rec[key] = dict(price_pass=len(matched))
            if not matched:
                continue
            if key=='cap4':
                result['wear_ceiling_at_cheapest'] = wear_ceiling(panel,opts,pair,rec['cheapest'])
            floor = max(0.,min(w for p,w in matched))
            bound = ideal_slots(panel,opts,pair,floor).get(key)
            result.update(min_sum=floor, bound_at_min=bound,
                          survivors=sum(p<=bound['max_face']+1e-7 for p,w in matched)
                                    if bound else 0)
    return dict(by_pair=stats, total=sum(v['pairs'] for v in stats),
                with_supply=sum(v['pairs'] for v in stats if v['ceilings']),
                by_gate={k:dict(price=sum(v.get(k,{}).get('price_pass',0) for v in stats),
                                after_wear=sum(v.get(k,{}).get('survivors',0) for v in stats))
                         for k in ('cap3','cap4')})


def sweep(asks, raw_sales, groups, schema, opts):
    results = {}
    for label,days,span in [('latest7',7,6),('rolling7',27,6),('month_relaxed',27,26)]:
        sales = parse_sales(raw_sales,groups,schema,days)
        replay = Replay(asks,sales,span)
        block = dict(sales=len(sales),titles=len(set(x.title for x,_ in sales)))
        for k in ((0,1,2) if label=='latest7' else (2,)):
            replay.reprice(1.)
            leaders = replay.search(opts,k)
            row = dict(as_seen=leaders)
            if k:
                row['required'] = {goal:replay.required_cut(opts,k,goal,leaders[goal])
                                   for goal in ('cap3','cap4','safe')}
                replay.reprice(.94)
                row['cut6'] = replay.search(opts,k,('cap4',))['cap4']
            block[str(k)] = row
        results[label] = block
    return results


def pair_capacity(candidates):
    """Maximise the weaker of two margins, allowing full depth to reset
    between exits. A negative optimum rules out two disjoint successes.
    Only individually successful pure-sale windows are necessary.
    """
    from itertools import combinations_with_replacement
    best = None
    for pair in combinations_with_replacement(candidates,2):
        n = sum(len(items) for d,items,t in pair)
        all_rows = []
        mat,lb,ub = [],[],[]
        def line(coeff,lo,hi):
            mat.append(coeff)
            lb.append(lo)
            ub.append(hi)
        for end,items,(mix,gs,gate) in pair:
            offset = len(all_rows)
            rows = [x for x,d in items]
            all_rows.extend(rows)
            def vec(a, weight=0.):
                res = np.zeros(n+1)
                res[offset:offset+len(rows)] = a
                res[-1] = weight
                return res
            for g in {x.group for x in rows} | set(mix):
                line(vec([x.group==g for x in rows]),mix.get(g,0),mix.get(g,0))
            lo = 10*max(z[0] for z in gs.values())
            hi = 10*min(z[1] for z in gs.values())
            line(vec([x.wear-x.uncertainty for x in rows])*1e4,lo*1e4,np.inf)
            line(vec([x.wear+x.uncertainty for x in rows])*1e4,-np.inf,hi*1e4-1e-5)
            bill = [c.cost_at(x.face_usd,(end-day).days) for x,day in items]
            line(vec(bill,1),-np.inf,gate['cap4'])
        for ix in e.old.s.conflicts(all_rows):
            row = np.zeros(n+1)
            row[ix]=1
            line(row,0,1)
        z = e.milp(np.r_[np.zeros(n),-1.],integrality=np.r_[np.ones(n),0.],
                   bounds=e.Bounds(np.r_[np.zeros(n),-np.inf],np.r_[np.ones(n),np.inf]),
                   constraints=e.LinearConstraint(mat,lb,ub),options={'mip_rel_gap':0.})
        if z.status==2:
            continue
        if not z.success or abs(z.fun-z.mip_dual_bound)>1e-6:
            raise ArithmeticError('uncertified pair')
        if best and best['weaker_margin'] >= -z.fun:
            continue
        picked = [x for x,v in zip(all_rows,z.x[:-1]) if v>.5]
        if len(picked)!=20 or list(e.old.s.conflicts(picked)):
            raise ArithmeticError('overlap in disjoint test')
        offset = 0
        nets, margins = [],[]
        for end,items,(mix,gs,gate) in pair:
            bunch = [(x,d) for (x,d),v in zip(items,z.x[offset:]) if v>.5]
            offset += len(items)
            left = sum(x.wear-x.uncertainty for x,d in bunch)/10
            right = sum(x.wear+x.uncertainty for x,d in bunch)/10
            if (Counter(x.group for x,d in bunch)!=mix
                    or left < max(t[0] for t in gs.values())-1e-10
                    or right >= min(t[1] for t in gs.values())):
                raise ArithmeticError('invalid mixture')
            cost = sum(c.cost_at(x.face_usd,(end-d).days) for x,d in bunch)
            margins.append(gate['cap4']-cost)
            nets.append([v-cost for v in gate['worst']])
        if abs(min(margins)+z.fun)>1e-6:
            raise ArithmeticError('wrong objective')
        best = dict(weaker_margin=float(-z.fun),net=nets,
                    ends=[d.isoformat() for d,_,_ in pair],mixes=[t[0] for _,_,t in pair])
    size=len(candidates)
    return dict(eligible_windows_and_mixes=size,pairs=size*(size+1)//2,best=best)


def calendar(asks, sales, opts, backup):
    """21 overlapping blocks. Re-use a single exit scenario throughout.
    Also require a complete ten-print witness with no pooled asks.
    """
    table, evidence = [], {}
    candidates = []
    for last in range(7, ASOF.day+1):
        end = ASOF.replace(day=last)
        week = [(x,d) for x,d in sales if 0 <= (end-d).days <= 6]
        if not week:
            table.append(dict(end=end.isoformat(),count=0))
            continue
        p = Replay(asks,week,end=end)
        trials = {}
        def trial(k):
            if k not in trials:
                trials[k] = p.search(opts,k)
            return trials[k]
        top = trial(10)
        rec = dict(end=end.isoformat(), count=len(week), best_net=top['cap4']['net'])
        table.append(rec)
        for goal in ('cap3','cap4','safe'):
            if top[goal]['margin'] < -1e-8:
                continue
            # Feasibility is monotone in the number of prints permitted.
            low, high = -1, 10
            while high-low > 1:
                mid = (low+high)//2
                if trial(mid)[goal]['margin'] >= -1e-8:
                    high = mid
                else:
                    low = mid
            rec['min_'+goal] = high
            if goal == 'cap4':
                rec['threshold_net'] = trial(high)[goal]['net']
                rec['before_threshold_net'] = trial(high-1)[goal]['net'] if high else None
        if 'min_cap4' not in rec:
            continue
        evidence[str(last)] = dict(least=trial(rec['min_cap4'])['cap4'])
        if len(week)<10:
            continue
        pure = Replay([],week,end=end)
        witness = pure.search(opts,10,('cap4',)).get('cap4')
        if not witness:
            continue
        evidence[str(last)]['pure'] = witness
        rec['pure_net'] = witness['net']
        if witness['margin'] < -1e-8:
            continue
        ids = pure.selected['cap4']
        # Search *all* individually passing regions for the two-batch test.
        for opt in opts:
            if pure.lower_cost(opt[0],opt[1],10)>opt[2]['cap4']+1e-7:
                continue
            q = pure.search([opt],10,('cap4',)).get('cap4')
            if q and q['margin']>=-1e-8:
                candidates.append((end,week,opt))
        chosen = [z for z in week if id(z[0]) in ids]
        if len(chosen)!=10:
            raise ArithmeticError('unverified batch')
        rec['first_used'] = min(day for _,day in chosen).isoformat()
        rec['last_used'] = max(day for _,day in chosen).isoformat()
        data = evidence[str(last)]
        data['buy_total_before_fees'] = sum(x.face_usd for x,d in chosen)
        data['wait_cost'] = sum(c.cost_at(x.face_usd,(end-d).days)-c.cost_at(x.face_usd)
                                for x,d in chosen)
        # Same ten inputs. No change of product grades or collection weights.
        same = [t for t in backup if t[0]==witness['mix']]
        other = Replay([],chosen,end=end).search(same,10,('cap4',)).get('cap4')
        data['same_ten_wax_net'] = other['net'] if other else None
        # Replan after losing a quoted wear, including its reported mirrors.
        left = [z for z in week if not any(z[0].overlaps(x) for x,_ in chosen)]
        alt = Replay([],left,end=end).search(opts,10,('cap4',)).get('cap4') if len(left)>=10 else None
        data['after_excluding_ten_net'] = alt['net'] if alt else None
        missed = []
        for victim,_ in chosen:
            sub = [z for z in week if not z[0].overlaps(victim)]
            q = Replay([],sub,end=end).search(opts,10,('cap4',)).get('cap4') if len(sub)>=10 else None
            missed.append(q['margin'] if q else None)
        data['leave_one'] = dict(cases=10,pass_count=sum(t is not None and t>=0 for t in missed),
                                  worst_margin=None if None in missed else min(missed))
    return dict(windows=table, positive_details=evidence, disjoint=pair_capacity(candidates))


def run(root, depth, first, second, eco, extra, expansion, more, domestic_cz,
        b4, b2, delta, legacy, spots, original_sales, independent_sales, recent):
    schema, groups = e.old.lab.scope(root)
    def money(rows, sites=CASH):
        return e.old.v.intake(rows,groups,schema,sites)
    common = r.intersection(*(r.read_panel(z,groups,schema)[0] for z in (first,second)))[1]
    earlier = money([row for period in ('late','extra') for row in legacy[period]
                     if row[0].rsplit(' (',1)[0] in groups])
    public,_ = e.old.lab.c.parse_new(spots,groups,schema)
    local = money([[n,f,p/e.FX,t] for n,f,p,t in eco+domestic_cz],{'ECO'})
    combined = (common+local+money(extra)+money(expansion)+money(more)+earlier+
                [x for x in public if x.source!='W' and not x.source.endswith('-BR')])
    asks, stats = e.old.lab.i.unique_to(combined,[])
    if {x.group for x in asks} != set(ORDER):
        raise ValueError('incomplete input coverage')
    rows = {**{n:b2[n] for n in e.old.NAMES}, **b4, **delta}
    offers = e.prepare(rows)[0]
    primary = e.book({n:[] for n in offers},offers,'eco')
    wx = e.old.v.order_depth(r.s.rv.validate(depth,True))
    book = select_book(primary,wx)
    opts = list(options(book))
    base = list(options(primary))
    panel = a.Residual(asks,0,1)
    single = {}
    sales = original_sales + independent_sales + recent
    hist = parse_sales(sales,groups,schema,27)
    for g in ORDER:
        fs = [x.face_usd for x in asks if x.group==g]
        vs = [x.face_usd for x,d in hist if x.group==g]
        single[g] = dict(bounds=ideal_one(panel,opts,g), min_ask=min(fs),
                         min_print=min(vs) if vs else None)
    independent = [z for z in opts if set(z[0]).isdisjoint(e.G4)]
    fixed = [t for t in opts if t[0]==r.MIX]
    gb = [t for t in opts if t[0]=={e.T.G:7,e.T.B:3} and
          all(lo<=.29784<hi for lo,hi,names in t[1].values())]
    if len(gb)!=1:
        raise ValueError('historical 7+3 band missing or ambiguous')
    last = parse_sales(sales,groups,schema,7)
    check = Replay(asks,last)
    return r.audit.rounded(dict(
        note='Offline pooled observations, not contemporaneous. Sales are not inventory.',
        cash_sources=stats, titles=len(set(x.title for x in asks)), windows=len(opts),
        mixes=len(set(tuple(sorted(m.items())) for m,_,_ in opts)),
        independent_windows=len(independent), eco_windows=len(base),
        wx_exits=sorted(n for n,v in book.items() if len(v)>=5 and v[0][1]=='Waxpeer'),
        ideal_one=single, pair_filter=pair_filter(panel,opts,hist),
        eco_latest_two=check.search(base,2)['cap4'],
        glove7_breakout3=dict(
            band=[max(t[0] for t in gb[0][1].values()),min(t[1] for t in gb[0][1].values())],
            gate=gb[0][2], listed=check.search(gb,0)['cap4'],
            latest_two=check.search(gb,2)['cap4'],
            rolling_two=Replay(asks,hist).search(gb,2)['cap4']),
        fixed_1612_latest={k:check.search(fixed,k).get('cap4') for k in (0,2,10)},
        independent_latest_two=check.search(independent,2)['cap4'],
        calendar=calendar(asks,hist,opts,list(options(wx))),
        scenarios=sweep(asks,sales,groups,schema,opts)))


if __name__ == '__main__':
    if len(sys.argv)!=18:
        raise SystemExit('ARCHIVE DEPTH FIRST SECOND ECO EXTRA EXPANSION MORE CZ B4 B2 DELTA '
                         'LEGACY SPOTS ORIGINAL_SALES INDEPENDENT_SALES RECENT')
    root,depth,first,second,*paths = sys.argv[1:]
    def read(p):
        return Path(p).read_text(encoding='utf-8-sig')
    print(json.dumps(run(root, json.loads(read(depth)),
          *(list(map(json.loads,read(p).splitlines())) for p in (first,second)),
          *(json.loads(read(p)) for p in paths)), indent=2,ensure_ascii=False,allow_nan=False))
