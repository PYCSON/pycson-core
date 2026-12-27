"""Offline price vs wear screen. A passive quote is NEVER observed inventory.
Study asks, observed wear samples at a synthetic bid, and a relaxed lower bound.
"""
from collections import Counter
from itertools import combinations, product
from pathlib import Path
import json
import math
import sys

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

import eco73 as e

r = e.rev
P90 = 'StatTrak™ P90 | Shallow Grave (Field-Tested)'
DUAL = 'StatTrak™ Dual Berettas | Melondrama (Field-Tested)'
FT = 'StatTrak™ Five-SeveN | Fowl Play (Field-Tested)'
WW = 'StatTrak™ Five-SeveN | Fowl Play (Well-Worn)'
XM = 'StatTrak™ XM1014 | XOXO (Field-Tested)'
BUZZ = 'StatTrak™ M4A4 | Buzz Kill (Minimal Wear)'
# Highest visible competing bids in fen. Not seller commitments.
TOP = {P90:4560, FT:8500, WW:8300, DUAL:2950}
EPS = e.old.TOL
ORDER = e.G4
ALT = {e.T.D:3,e.T.G:6,e.T.S:1}


def limits(mix, groups, offers):
    """Require depth, peak and floor in every removal, including no removal.
    Q3 net > EPS. Q4 also needs Q2 >= 1, Q3 > EPS, and Q4 >= 0.
    """
    titles = e.probabilities(mix, groups)
    visible = {n:offers.get(n,{}) for n in titles}
    labels = sorted({k for row in visible.values() for k in row})
    def check(drop):
        b = e.book({n:[] for n in titles}, visible, 'eco', drop)
        return e.score(mix, groups, b, 1., e.LOSS, e.EXTRA)
    cases = [check(())] + [check((k,)) for k in labels]
    if not all(z['eligible'] for z in cases):
        return None
    def proceeds(cases):
        return [min(x)+1 if None not in x else None
                for x in zip(*(z['net'] for z in cases))]
    a,b,c = proceeds(cases)
    return dict(drops=len(labels), ordinary=proceeds(cases[:1]), worst=[a,b,c],
                cap3=min(a-1,b-EPS), cap4=None if c is None else min(a-1,b-EPS,c))


def key(mix):
    return ''.join(str(mix.get(g,0)) for g in ORDER)


def cost_at(face, days=0):
    """All capital tied up another 'days' in addition to 14 base days."""
    if not (0 < face < 1e6 and 0 <= days <= 365):
        raise ValueError('face or days')
    return face*(r.RATE+1.02*.05*days/365)


def annotate(plan, gate):
    def net(returns):
        return [p-plan['cost'] if p is not None else None for p in returns]
    a,b,c = worst = net(gate['worst'])
    ok = a >= 1 and b > EPS
    return dict(**plan, ordinary=net(gate['ordinary']), worst=worst,
                pass3=ok, pass4=ok and c is not None and c>=0)


class Panel:
    """One material variable plus mutually exclusive bid alternatives.
    Float intervals are preserved exactly, without reducing bid-side uncertainty.
    """
    def __init__(self, rows, mode, prices=TOP, premium=1, outside=10):
        if (mode not in ('eco_samples','pooled_samples') or type(premium)!=int
                or not 0 <= premium <= 10000 or any(
                type(v)!=int or not 0 < v < 10**7 for v in prices.values())):
            raise ValueError('scenario')
        if not rows or any(x.marked or x.venue!='proxy' or x.day!=e.T.LATE
                           or not 0 < x.face_usd < 1e6 for x in rows):
            raise ValueError('unusable ask')
        if type(outside)!=int or not 0<=outside<=10:
            raise ValueError('outside wear count')
        self.n = n = len(rows)
        alt = [x for x in rows if x.title in prices
               and (mode=='pooled_samples' or x.source=='ECO')]
        seq = self.seq = list(rows)+alt
        self.face = [x.face_usd for x in rows]+[
            (prices[x.title]+premium)/(100*e.FX) for x in alt]
        self.cost = [cost_at(f) for f in self.face]
        self.groups = list(dict.fromkeys(x.group for x in seq))
        self.floor = {}
        self.saving = {}
        for g in self.groups:
            self.floor[g] = a = min(v for v,x in zip(self.cost,rows) if x.group==g)
            self.saving[g] = a-min([a]+[v for v,x in zip(self.cost[n:],alt) if x.group==g])
        I,J,V = [],[],[]
        def line(cols,values=None):
            i=len(self.lb)
            I.extend([i]*len(cols))
            J.extend(cols)
            V.extend([1.]*len(cols) if values is None else values)
            self.lb.append(0.)
            self.ub.append(1.)
        self.lb,self.ub=[],[]
        for g in self.groups:
            line([i for i,x in enumerate(seq) if x.group==g])
        line(range(n,len(seq)))
        for sign in (-1,1):
            line(range(len(seq)),[1e4*(x.wear+sign*x.uncertainty) for x in seq])
        for indices in e.old.s.conflicts(seq):
            line(indices)
        # Only hypothetical bids on nonlocal wear observations consume
        # this budget. Unmodified cash asks from all venues stay available.
        self.outside=outside
        if outside<10:
            line([i for i,x in enumerate(seq) if i>=n and x.source!='ECO'])
            self.ub[-1]=outside
        self.matrix = coo_matrix((V,(I,J)),shape=(len(self.lb),len(seq))).tocsc()

    def bound(self,mix,k):
        """Underprice even the best fill by relaxing wear and available quantities."""
        savings = sorted((self.saving[g] for g,count in mix.items()
                          for _ in range(count)), reverse=True)
        return sum(self.floor[g]*v for g,v in mix.items())-sum(savings[:k])

    def build_prices(self):
        """Relax cross-venue cliques. Price scarce wear, bid slots, and
        nonlocal templates using a finite set of nonnegative multipliers.
        Each resulting bound is safe even if this grid misses its optimum.
        """
        outside = [0.,.3,.65,1.,1.4,2.,3.] if self.outside<10 else [0.]
        grid = list(product((0.,.5,1.,2.,3.,4.,5.,6.,8.,10.,12.,16.,24.,40.),
                            (0.,.25,.5,.7,.85,1.,1.2,1.5,2.,3.),outside))
        w,q,h = np.asarray(grid).T
        prefix = {}
        for g in self.groups:
            idx = [i for i,x in enumerate(self.seq) if x.group==g]
            raw = np.array([[self.cost[i],self.seq[i].wear+self.seq[i].uncertainty,
                             float(i>=self.n),float(i>=self.n and self.seq[i].source!='ECO')]
                            for i in idx])
            table = np.column_stack([np.ones(len(w)),w,q,h])@raw.T
            top = min(10,len(idx))
            a = np.partition(table,top-1,axis=1)[:,:top]
            prefix[g] = np.sort(a,axis=1).cumsum(axis=1).T
        self.priced = (w,q,h,prefix)

    def lower_cost(self,mix,groups,k):
        """Lower bound for complete recipes, never for reserved pairs."""
        if not hasattr(self,'priced'):
            self.build_prices()
        w,q,h,prefix = self.priced
        if any(g not in prefix or len(prefix[g])<n for g,n in mix.items()):
            return math.inf
        hi = min(groups[g][1] for g in mix)
        value = sum(prefix[g][n-1] for g,n in mix.items())-w*(hi*10)-q*k-h*self.outside
        return max(self.bound(mix,k),float(value.max()))

    def solve(self,mix,groups,k,pair=None):
        """Optional two reserved P90s with a raw-wear sum in [0.30, pair].
        The eight remaining items must fit the *entire* interval. Check
        collisions with any actual incoming pair separately before using it.
        """
        if type(k)!=int or not 0<=k<=10:
            raise ValueError('bid count')
        e.probabilities(mix,groups)
        lo = max(groups[g][0] for g in mix)
        hi = min(groups[g][1] for g in mix)
        if lo>=hi or set(mix)-set(self.groups):
            return None
        need = dict(mix)
        low_w = high_w = 0.
        if pair is not None:
            if not .30 <= pair < .76 or mix.get(e.T.G,0)<2:
                raise ValueError('invalid FT pair envelope')
            need[e.T.G]-=2
            low_w,high_w = .30/.75, pair/.75
        counts = [need.get(g,0) for g in self.groups]
        lb,ub = self.lb[:], self.ub[:]
        size = len(counts)+3
        lb[:size] = counts+[0,1e5*lo-1e4*low_w,-np.inf]
        ub[:size] = counts+[k,np.inf,1e5*hi-1e4*high_w-1e-5]
        res = milp(self.cost, integrality=1, bounds=Bounds(0,1),
                   constraints=LinearConstraint(self.matrix,lb,ub),
                   options={'mip_rel_gap':0.})
        if res.status==2:
            return None
        if not res.success or abs(res.fun-res.mip_dual_bound)>1e-6:
            raise ArithmeticError('uncertified purchase optimum')
        idx = np.flatnonzero(res.x>.5).tolist()
        chosen = [self.seq[i] for i in idx]
        passive = [self.seq[i] for i in idx if i>=self.n]
        mean = sum(x.wear for x in chosen)/10
        err = sum(x.uncertainty for x in chosen)/10
        face = sum(self.face[i] for i in idx)
        cost = cost_at(face)
        lower,upper = mean-err+low_w/10,mean+err+high_w/10
        if (Counter(x.group for x in chosen)!=Counter(need) or list(e.old.s.conflicts(chosen))
                or len(passive)>k or sum(x.source!='ECO' for x in passive)>self.outside
                or lower<lo-1e-10 or upper>=hi or
                abs(cost-res.fun)>1e-6 or cost<self.bound(need,k)-1e-6):
            raise ArithmeticError('invalid or repeated item')
        return dict(mix=key(mix), max_fills=k, fills=len(passive),
                    outside_templates=dict(Counter(x.title for x in passive if x.source!='ECO')),
                    bid_templates=dict(Counter(x.title for x in passive)),
                    remaining=dict(Counter(self.seq[i].title for i in idx if i<self.n)),
                    cost=cost, face_cny=face*e.FX, mean_range=[lower,upper],
                    room=min(lower-lo,hi-upper)),chosen


def search(panel,groups,offers,counts=range(11)):
    """Rank *all* mixes by the margin left to the worst Q2/3/4 cap.
    Skip exact solves only with a provable upper bound on that margin.
    """
    gates = [(m,limits(m,groups,offers)) for m in e.universe(ORDER) if len(m)>1]
    good = [(m,g) for m,g in gates if g and g['cap4'] is not None]
    cap = limits(r.MIX,groups,offers)
    if not cap or cap['cap4'] is None:
        raise ValueError('insufficient depth on focus recipe')
    focus,best = [],[]
    for k in counts:
        by_ceiling = sorted(((g['cap4']-panel.lower_cost(m,groups,k),m,g) for m,g in good),
                            key=lambda t:-t[0])
        top = None
        checked = 0
        for ceiling,mix,gate in by_ceiling:
            if top is not None and ceiling<top['margin']-1e-7:
                break
            plan = panel.solve(mix,groups,k)
            checked+=1
            if plan is None:
                continue
            detail = annotate(plan[0],gate)
            margin = gate['cap4']-detail['cost']
            if top is None or margin>top['margin']:
                top = dict(**detail, margin=margin)
        best.append(dict(upper=by_ceiling[0][0], solved=checked, best=top))
        if k<=9:
            z = panel.solve(r.MIX,groups,k)
            focus.append(dict(**annotate(z[0],cap),floor=panel.bound(r.MIX,k)))
    return dict(eligible=len(good), focus=focus, adaptive=best)


def complement(rows,held):
    """Reserve two distinct candidate floats. Block both assets and all mirrors."""
    if (len(held)!=2 or any(x.title!=P90 or x.group!=e.T.G or x.marked
                            or x.venue!='proxy' or x.day!=e.T.LATE
                            or x.raw-x.err<.15 or x.raw+x.err>=.38 for x in held)
            or held[0].overlaps(held[1])):
        raise ValueError('two different unambiguous FT P90s required')
    return [x for x in rows if not any(x.overlaps(h) for h in held)]


def pair_study(rows,groups,offers):
    """Cheapest observed pair in a fixed eligibility box, then reverse-price it.
    Prices BELOW the selected asks are counterfactuals, including when another
    venue displays the same wear. Do not infer seller or buyer identity.
    """
    possible = [(x,y) for x,y in combinations([x for x in rows if x.title==P90
                   and x.raw-x.err>=.15],2) if not x.overlaps(y) and
                x.raw+x.err+y.raw+y.err<=.40]
    if not possible:
        return None
    held = min(possible,key=lambda h:sum(x.face_usd for x in h))
    panel = Panel(complement(rows,held),'eco_samples')
    face = sum(x.face_usd for x in held)*e.FX
    limit = sum(x.raw+x.err for x in held)
    hypothetical = (TOP[P90]+1)*2/100
    result = dict(raw_sum_upper=limit,observed_cny=face,
                  simulated_cny=hypothetical, pair_price_not_filled=True)
    for mix in [r.MIX,ALT]:
        gate = limits(mix,groups,offers)
        if not gate or gate['cap4'] is None:
            raise ValueError('missing depth')
        curve = []
        for k in range(8):
            fit = panel.solve(mix,groups,k,limit)
            if fit is None:
                curve.append(None)
                continue
            plan,chosen = fit
            if len(chosen)!=8 or list(e.old.s.conflicts([*held,*chosen])):
                raise ArithmeticError('reused locked pair')
            rest = plan['face_cny']
            def pair_cap(j, days=0):
                return gate['cap'+str(j)]*e.FX/cost_at(1.,days)-rest
            def calc(price,days=0):
                z = annotate(dict(cost=cost_at((rest+price)/e.FX,days)),gate)
                return [z['worst'][1],z['worst'][2]]
            trial = calc(hypothetical)
            total = cost_at((rest+hypothetical)/e.FX)
            base = e.book({n:[] for n in offers},offers,'eco')
            risk = e.score(mix,groups,base,total,e.LOSS,e.EXTRA)
            curve.append(dict(max_local=k,local=plan['fills'],eight_cny=rest,
                       bid_templates=plan['bid_templates'],remaining=plan['remaining'],
                       mean_upper=plan['mean_range'][1],pair_cap3=pair_cap(3),
                       pair_cap4=pair_cap(4),pair_cap4_extra7d=pair_cap(4,7),
                       pair_as_asked=calc(face), pair_repriced=trial,
                       extra7d=calc(hypothetical,7),
                       extra30d=calc(hypothetical,30),
                       added_cost_1pct=[v-total*.01 for v in trial],
                       no_drop_loss_probability3=risk['loss3'],
                       no_drop_worst_outcome3=risk['worst3']))
        result[key(mix)] = curve
    return result


def ranges(rows,offers):
    """All observed joint 1612 bands plus a labelled *upper bound*.
    A one-price preview must never become an executable depth observation.
    """
    books = e.book({n:[] for n in offers},offers,'eco')
    if BUZZ in books:
        raise ValueError('update model for actual MW Buzz Kill depth')
    preview = e.eco_net(658)
    hypothetical = dict(books)
    hypothetical[BUZZ] = [(preview,'optimistic ceiling')]*4
    # Windows only needs grade availability. Apply cash tests separately.
    mask = {n:[100.]*len(line) for n,line in hypothetical.items()}
    seq = []
    for lo,hi,m in r.s.rv.L.windows({g:r.s.EX[g] for g in ORDER},mask,3,True):
        if set(m)!=set(ORDER):
            continue
        gs = {g:(lo,hi,names) for g,names in m.items()}
        z = e.cheapest(rows,r.MIX,gs)
        if z is None:
            continue
        price = z[0]['cost']
        def net(books):
            return e.score(r.MIX,gs,books,price,e.LOSS,e.EXTRA)['net']
        seq.append(dict(band=[lo,hi],cost=price,net=net(books),
                        preview_ceiling_only=net(hypothetical) if BUZZ in m[e.T.G] else None))
    return seq


def run(root,first,second,asks,extra,books):
    schema,groups = e.old.lab.scope(root)
    if schema[P90.rsplit(' (',1)[0]]!=(0.,.75):
        raise ValueError('unexpected normalization')
    old = r.intersection(*(r.read_panel(a,groups,schema)[0] for a in (first,second)))[1]
    local = e.old.v.intake([[n,f,p/e.FX,t] for n,f,p,t in asks],groups,schema,{'ECO'})
    local = [x for x in local if x.group in ORDER]
    if set(x.title for x in local)!=set(TOP):
        raise ValueError('unexpected local scope')
    incoming = e.old.v.intake(extra,groups,schema,{'Land','LIS','Baltic','Trackly'})
    if any(x.group not in ORDER for x in incoming):
        raise ValueError('unexpected collection')
    rows = old+local+incoming
    offers,_ = e.prepare(books)
    focus = {skin+' ('+grade+')' for g in ORDER for skin,a,b in r.s.EX[g]
             for grade in [('Minimal Wear' if skin.endswith(('Cyrex','Dragonfire'))
                           else 'Field-Tested')]}
    if not focus<=set(offers) or len(focus)!=8:
        raise ValueError('missing exit')
    mapping = r.s.groups({n:[100.]*len(offers[n]) for n in focus})
    result = dict(state='Offline. Bids are NOT fills. Asynchronous samples.',
                  inputs=dict(previous=len(old),local=len(local),
                    extra_by_source=dict(Counter(x.source for x in incoming)),
                    extra_matching=e.old.lab.i.unique_to(incoming,old+local)[1],
                    total=len(rows)), input_bids_fen=TOP,premium_fen=1,
                  usd_in_cny=e.FX,entry_multiplier=r.RATE,
                  limits={key(m):limits(m,mapping,offers) for m in [r.MIX,ALT]},
                  bands=ranges(rows,offers), locked_pair=pair_study(rows,mapping,offers))
    observed = Panel(rows,'eco_samples')
    result['direct'] = {key(m):annotate(observed.solve(m,mapping,0)[0],
                                        result['limits'][key(m)]) for m in (r.MIX,ALT)}
    for mode in ('eco_samples','pooled_samples'):
        result[mode] = search(Panel(rows,mode),mapping,offers)
    restricted = []
    for h in [1,2,3]:
        p = Panel(rows,'pooled_samples',outside=h)
        study = search(p,mapping,offers,[10])
        z = p.solve(r.MIX,mapping,9)[0]
        restricted.append(dict(max_external_templates=h,
                       focus=annotate(z,result['limits']['1612']),
                       adaptive=study['adaptive'][0]['best']))
    result['external_limits']=restricted
    return r.audit.rounded(result)


if __name__=='__main__':
    if len(sys.argv)!=7:
        raise SystemExit('ARCHIVE FIRST16 SECOND16 ASKS EXTRA BOOKS')
    def read(path):
        return Path(path).read_text(encoding='utf-8')
    def lines(path):
        return list(map(json.loads,read(path).splitlines()))
    root,first,second,asks,extra,books=sys.argv[1:]
    result=run(root,lines(first),lines(second),json.loads(read(asks)),
               json.loads(read(extra)),json.loads(read(books)))
    print(json.dumps(result,ensure_ascii=False,allow_nan=False,indent=2))
