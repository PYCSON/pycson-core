"""Reprice the exit book as a function of *projected* wear. Offline study.
No purchase actions, no seller metadata and no order quantities as extra depth.
"""
from collections import Counter
from itertools import combinations
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np
from scipy.optimize import milp, Bounds, LinearConstraint
from scipy.sparse import csr_matrix, vstack

import frontier315 as f

e, c, a = f.e, f.c, f.a
ro = f.r.s.rv.L.ro
FIVE = ('Gallery','Danger Zone','Fracture','Recoil','Revolution')
ST = 'StatTrak™ '


def catalog(root, names=FIVE):
    with ZipFile(Path(root)/'PYCSON_313_replay.zip') as src:
        records = json.loads(src.read('PYCSON_313_replay/app/schema.json'))
    schema, groups, outputs = {}, {}, {}
    for level, name, ins, outs in records:
        g = name.removeprefix('The ').removesuffix(' Collection')
        if level != 'Cla' or g not in names:
            continue
        if g in outputs or len(outs) != 2:
            raise ValueError('unexpected case')
        for skin, low, high in ins:
            if ST+skin in groups:
                raise ValueError('ambiguous material')
            schema[ST+skin] = low/100, high/100
            groups[ST+skin] = g
        outputs[g] = [(ST+skin, low/100, high/100) for skin,low,high in outs]
    if set(outputs) != set(names):
        raise ValueError('unknown case')
    return schema, groups, outputs


def levels(outputs, rows, conditional, guard=ro.GUARD, fx=e.FX):
    """Only explicit float-only limits are interpretable. Map their endpoints
    to the common normalized mean, with a guard in OUTPUT wear units.
    """
    if not 0 <= guard < .01:
        raise ValueError('guard')
    mapping = {skin:(lo,hi) for group in outputs.values() for skin,lo,hi in group}
    if len(mapping) != 2*len(outputs):
        raise ValueError('missing or duplicate result')
    levels = []
    for title, lines in rows.items():
        base, grade = title.rsplit(' (',1)
        if not grade.endswith(')'):
            raise ValueError('bad title')
        start, stop = mapping[base]
        j = ro.GRADES.index(grade[:-1])
        bottom, top = ro.EDGES[j:j+2]
        if max(bottom,start)>=min(top,stop):
            raise ValueError('impossible output')
        for who, quantity, price, interval in lines:
            if type(who)!=int or who<0 or type(quantity)!=int or not 1<=quantity<=999:
                raise ValueError('ambiguous order')
            cash = e.eco_net(price, fx)
            l,h = bottom,top
            if interval is not None:
                if (not isinstance(interval,list) or len(interval)!=2 or
                        not all(type(u) in (float,int) for u in interval)
                        or not l<=interval[0]<interval[1]<=h):
                    raise ValueError('unusable predicate')
                if not conditional:
                    continue
                l,h = interval
            # Grade extrema 0 and 1 do not need an adjacent-grade buffer.
            lo = max(0., (l+(guard if l>0 else 0)-start)/(stop-start))
            hi = min(1., (h-(guard if h<1 else 0)-start)/(stop-start))
            if lo < hi:
                levels.append((lo,hi,base,title,who,cash))
    return levels


def active(outputs, lines, mean):
    prices = {}
    sku = {}
    for low,high,base,title,buyer,price in lines:
        if low <= mean < high:
            if sku.setdefault(base,title)!=title:
                raise ValueError('ambiguous grade')
            d = prices.setdefault(title,{})
            d[buyer] = max(price,d.get(buyer,0.))
    book = {name:sorted(((v,'ECO') for v in b.values()),reverse=True)
            for name,b in prices.items() if len(b)>=5}
    enabled = {}
    for g,pair in outputs.items():
        names = tuple(sku.get(base) for base,_,_ in pair)
        if all(name in book and book[name][3][0]*(1-e.LOSS)>=12 for name in names):
            enabled[g] = names
    return enabled, {n:book[n] for pair in enabled.values() for n in pair}


def tiles(outputs, rows, conditional, fx=e.FX, fixed=None):
    lines = levels(outputs,rows,conditional,fx=fx)
    # Previously screened ranks are already NET (prior to the last 1%).
    # Each title's ladder stays at its original site.
    for g,group in outputs.items():
        for name,start,end in group:
            for i,grade in enumerate(ro.GRADES):
                t = name+' ('+grade+')'
                v = (fixed or {}).get(t)
                if not v or len(v)<5:
                    continue
                if (t in rows or len({site for price,site in v})>1 or
                        any(not 0<price<1e6 for price,site in v) or
                        any(x[0]<y[0] for x,y in zip(v,v[1:]))):
                    raise ValueError('conflicting fixed line')
                lo = max(0.,(ro.EDGES[i]+(ro.GUARD if i else 0.)-start)/(end-start))
                hi = min(1.,(ro.EDGES[i+1]-(ro.GUARD if i<4 else 0.)-start)/(end-start))
                if lo<hi:
                    lines.extend((lo,hi,name,t,j,price) for j,(price,site) in enumerate(v))
    edges = sorted({v for l,h,*_ in lines for v in (l,h)})
    result = []
    for l,h in zip(edges,edges[1:]):
        if h-l<1e-12:
            continue
        enabled,book = active(outputs,lines,(l+h)/2)
        for title in book:
            if title in (fixed or {}):
                book[title] = fixed[title]
        if len(enabled)<2:
            continue
        if result and result[-1][1]==l and result[-1][2:]==(enabled,book):
            result[-1]=(result[-1][0],h,enabled,book)
        else:
            result.append((l,h,enabled,book))
    return result


def pack(panel, tile, k=0, rank=4, centered=False, exclude=None, require=(), relax=False, only_q3=False, exact=False):
    """Choose the ten units and their outcome weights in the same MILP.
    centered=True relaxes every wear error to zero. Used as an upper check.
    """
    low,high,enabled,book = tile
    idx = [i for i,x in enumerate(panel.seq) if x.group in enabled and
           (exclude is None or not exclude(x))]
    n = len(idx)
    if n<10:
        return None
    seq = [panel.seq[i] for i in idx]
    paid = np.array([panel.cost[i] for i in idx])
    if (only_q3 and rank!=3) or rank not in (3,4) or type(k)!=int or not 0<=k<=10:
        raise ValueError('gate')
    rows, mins, maxs = [], [], []
    ones = np.ones(n)
    def add(v,left=-np.inf,right=np.inf,z=0.):
        rows.append(np.r_[v,z])
        mins.append(left)
        maxs.append(right)
    add(ones,10,10)
    add(np.array([i>=panel.n for i in idx],float),left=k if exact else 0,right=k)
    w = np.array([x.wear for x in seq])
    err = np.zeros(n) if centered else np.array([x.uncertainty for x in seq])
    # For real lots the ENTIRE error interval must fit. Only anonymous
    # theoretical slots may choose the most favourable wear in a range.
    floor, ceiling = w-err, w+err
    flex = getattr(panel,'slots',{})
    for i,x in enumerate(seq):
        if id(x) in flex:
            lo,hi = flex[id(x)]
            floor[i],ceiling[i] = hi,lo
    add(floor*1e4,low*1e5)
    add(ceiling*1e4,right=high*1e5-(0 if centered else 1e-5))
    weight = {g:np.array([x.group==g for x in seq],float)/20 for g in enabled}
    for family in require:
        add(np.array([x.group in family for x in seq],float),1)
    by_name = {t:weight[g] for g,pair in enabled.items() for t in pair}
    income = [sum(v*book[t][j][0]*(1-e.LOSS) for t,v in by_name.items()) for j in (2,3,4)]
    for j in ([1] if only_q3 else range(rank-1)):
        add(paid-income[j],right=-e.EXTRA-(0 if only_q3 else (1.,c.EPS,0.)[j]),z=1.)
    # Put the largest possible contribution over the weakest possible
    # sum of all OTHER contributions, just as in reverse82.gate.
    for t,v in by_name.items():
        third, fourth = (book[t][i][0]*(1-e.LOSS) for i in (2,3))
        add(v*(.55*third+.45*fourth)-.45*income[1],right=0.)
    matrix = csr_matrix(rows)
    offset = len(panel.groups)+3
    if len(panel.lb)>offset:
        # Mirror-identity and chronological exclusions from Replay.
        sub = panel.matrix[offset:,idx].tocoo()
        sparse = csr_matrix((sub.data,(sub.row,sub.col)),shape=(sub.shape[0],n+1))
        matrix = vstack((matrix,sparse),format='csc')
        mins.extend(panel.lb[offset:])
        maxs.extend(panel.ub[offset:])
    m = milp(np.r_[np.zeros(n),-1],integrality=None if relax else np.r_[ones,0],
             bounds=Bounds(np.r_[np.zeros(n),-np.inf],np.r_[ones,np.inf]),
             constraints=LinearConstraint(matrix,mins,maxs),
             options={'mip_rel_gap':0.})
    if m.status==2:
        return None
    if relax and m.success:
        return -m.fun
    if not m.success or abs(m.fun-m.mip_dual_bound)>1e-6:
        raise ArithmeticError('no optimum')
    hit = m.x[:-1]>.5
    chosen = [x for ok,x in zip(hit,seq) if ok]
    mix = dict(Counter(x.group for x in chosen))
    band = {g:(low,high,enabled[g]) for g in mix}
    cap = a.gate(mix,band,book)
    p = float(paid[hit].sum())
    l,h = [float(np.sum(vec[hit])/10) for vec in (floor,ceiling)]
    days = [panel.days[id(x)] for x in chosen if id(x) in panel.days]
    slots = sum(id(x) in flex for x in chosen)
    if (cap is None or len(chosen)!=10 or list(e.old.s.conflicts(chosen))
            or l<low-1e-10 or h>high+1e-10 or (not centered and h>=high)
            or abs(m.fun+(cap['worst'][1] if only_q3 else cap['cap'+str(rank)])-p)>1e-6
            or len(days)+slots>k or (exact and len(days)+slots!=k)
            or (days and (max(days)-min(days)).days>panel.span)):
        raise ArithmeticError('invoice or eligibility')
    value = f.risk_budget(mix,band,cap,book)
    net = [z-p for z in cap['worst']]
    loss = sum(v for t,v in value['probability'].items() if value['outcomes'][t]<p)
    return dict(mix=mix,band=[low,high],mean=None if flex else [l,h],cost=p,net=net,
                theoretical_slots=slots,
                margin=net[1] if only_q3 else cap['cap'+str(rank)]-p,loss4=loss,peak=cap['peak'],
                paid_face=sum(x.face_usd*(1 if id(x) in panel.days or id(x) in flex else panel.fraction) for x in chosen),
                fraction=panel.fraction,
                inputs=dict(Counter(x.title for x in chosen)),
                sites=dict(Counter(x.source for x in chosen)),prints=len(days),
                outcomes={t:[v, value['outcomes'][t]-p] for t,v in value['probability'].items()}),chosen


def best(panel, blocks, stats=None, **kwargs):
    # LP relaxations allow fractions of pieces and even of group counts.
    # Only screen a tile when the upper bound cannot beat the incumbent.
    bounds = [(pack(panel,q,relax=True,**kwargs),q) for q in blocks]
    order = sorted([(v,q) for v,q in bounds if v is not None],reverse=True,key=lambda z:z[0])
    lead, selected, calls = None, [], 0
    for bound, q in order:
        if lead is not None and bound < lead['margin']-1e-6:
            break
        calls += 1
        z = pack(panel,q,**kwargs)
        if z and z[0]['margin']>bound+1e-6:
            raise ArithmeticError('LP bound')
        if z and (lead is None or z[0]['margin']>lead['margin']):
            lead, selected = z
    if stats is not None:
        stats.update(tiles=len(bounds), lp_feasible=len(order), integer_solves=calls)
    return lead,selected


def discount(panel, blocks, k, rank, **kwargs):
    """Find the first repricing of regular asks which clears all chosen gates.
    Do not discount any of the historical replacements a second time.
    """
    fraction = 1.
    try:
        for _ in range(12):
            panel.reprice(fraction)
            z,v = best(panel,blocks,k=k,rank=rank,**kwargs)
            if not z:
                return None
            if z['margin']>=-1e-7 and (fraction==1. or abs(z['margin'])<1e-7):
                return dict(cut=1.-fraction,basket=z)
            slope = sum(x.face_usd*f.r.RATE for x in v if id(x) not in panel.days and id(x) not in getattr(panel,"slots",{}))
            if slope<=0:
                raise ArithmeticError('need regular asks')
            fraction = min(1.,fraction+z['margin']/slope)
            if fraction<=0:
                raise ValueError('no ordinary budget on route')
        raise ArithmeticError('not converged')
    finally:
        panel.reprice(1.)


WW = ST+'UMP-45 | Neo-Noir (Well-Worn)'
BS = ST+'UMP-45 | Neo-Noir (Battle-Scarred)'
AUG = a.AUG
GA, CS = 'Gallery','CS20'


def bids(orders):
    top = {}
    if set(orders)!={AUG,WW,BS}:
        raise ValueError('material ladder')
    for name,rows in orders.items():
        valid = []
        for who,qty,p,cond in rows:
            if type(qty)!=int or qty<1 or type(who)!=int or who<0:
                raise ValueError('order')
            e.eco_net(p)
            if cond is None:
                valid.append(round(100*p))
        top[name]=(max(valid)+1)/100.
    return top


def passive(rows, exits, limits, *, optimistic=False, days=6):
    """One hypothetical unit per fill. Even a visible many-unit BID supplies
    zero real stock. Optimistic mode relaxes all reserved wear to be chosen
    by us. Robust mode covers any WW UMP and any AUG from 0.15 to 0.23.
    """
    if len(exits)!=1 or set(limits)!={AUG,WW,BS}:
        raise ValueError('need the four FT outcomes and three input bids')
    lo,hi,enabled,book = exits[0]
    if (set(enabled)!={GA,CS} or
        any(not t.endswith(' (Field-Tested)') for pair in enabled.values() for t in pair)):
        raise ValueError('FT only')
    pool = [x for x in rows if x.group in enabled]
    panel = a.Residual(pool,0,1.)
    groups = {g:(lo,hi,pair) for g,pair in enabled.items()}
    best_by_count = {}
    for ga in range(1,10):
        mix = {GA:ga,CS:10-ga}
        gate = a.gate(mix,groups,book)
        if not gate:
            continue
        for u in range(ga+1):
            for aug in range(10-ga+1):
                k = u+aug
                # The optimistic upper bound also covers BS. Relax its
                # price and minimum wear to WW and ignore the lower edge.
                # Robust rows assume only WW and the specified FT range.
                if limits[BS]<limits[WW]:
                    raise ValueError('cheaper BS')
                lower = u*.38+aug*.15/.4
                upper = lower if optimistic else u*.45+aug*.23/.4
                needed = +Counter({GA:ga-u,CS:10-ga-aug})
                if any(g not in panel.p.groups for g in needed):
                    continue
                plan = panel.fit((needed,0 if optimistic else 10*lo-lower,10*hi-upper,0.))
                if not plan:
                    continue
                z,keep = plan
                total = limits[WW]*u+limits[AUG]*aug
                bill = z['cost']+(c.cost_at(total/e.FX,days) if k else 0.)
                room = gate['cap4']-bill
                cap = (gate['cap4']-z['cost'])*e.FX/c.cost_at(1.,days)
                key = str(k)
                if key not in best_by_count or best_by_count[key]['margin']<room:
                    avg = [z['mean_range'][0]+lower/10,z['mean_range'][1]+upper/10]
                    best_by_count[key] = dict(mix=mix,ump=u,aug=aug,margin=room,
                         fill_face_cny=total,max_fill_cny=cap,
                         remainder_cny=z['remainder_cny'],mean=avg,
                         base=dict(Counter(x.title for x in keep)),
                         cost=bill,net=[v-bill for v in gate['worst']])
    return best_by_count


class InboundBound(c.Panel):
    """Optimistic bound ONLY. Two arrival slots of each kind, use at most
    two in total. Grant perfect wear selection and distinct units, no wait.
    Give every BS UMP the cheaper WW price. These are not sale prints.
    """
    def __init__(self, asks, limits):
        self.slots = {}
        alt = []
        for label,g,price,lo,hi in [
                ('UMP WW/BS',GA,min(limits[WW],limits[BS]),.38,1.),
                ('AUG FT',CS,limits[AUG],.15/.40,.38/.40)]:
            if not 0<price<1e6:
                raise ValueError('slot price')
            for j in range(2):
                q = price/e.FX
                x = e.old.v.i.Incoming(f'SIMULATED {label} {j+1}',g,'proxy',q,
                    (lo+hi)/2,0.,0.,0.,False,'MODEL',e.T.LATE,q)
                self.slots[id(x)] = (lo,hi)
                alt.append(x)
        super().__init__(list(asks)+alt,'eco_samples',prices={})
        self.n = len(asks)
        self.days = {}
        self.reprice(1.)

    def reprice(self, fraction):
        if not 0<fraction<=1:
            raise ValueError('ordinary-price fraction')
        self.fraction = fraction
        self.cost = [c.cost_at(x.face_usd*(1 if id(x) in self.slots else fraction))
                     for x in self.seq]


def pair_budget(rows, exits, limits, days=6, prints=()):
    """Strict 5+5 case, two DISTINCT WW arrivals. The same eight quoted
    pieces must work for every wear in the chosen interval. No history.
    """
    (low,high,enabled,book), = exits
    mix = {GA:5,CS:5}
    if set(enabled)!=set(mix) or not all(t.endswith(' (Field-Tested)')
            for pair in enabled.values() for t in pair):
        raise ValueError('only two FT families')
    gate = a.gate(mix,{g:(low,high,v) for g,v in enabled.items()},book)
    if not gate:
        return None
    base = [x for x in rows if x.group in mix]
    if set(x.group for x in base)!=set(mix):
        return None
    residual = a.Residual(base,0,1.)
    loading = c.cost_at(1./e.FX)
    held = c.cost_at(1./e.FX,days)
    pair = 2*limits[WW]
    study = {}
    for ceiling in (.40,.42,.44,.45):
        plan = residual.fit((Counter({GA:3,CS:5}),10*low-.76,10*high-2*ceiling,0.))
        if not plan:
            continue
        z,items=plan
        face = z['remainder_cny']
        budget = dict(third=gate['worst'][1]-c.EPS, joint=gate['cap4'],
                      cost_up_one=gate['cap4']/1.01)
        caps = {n:(v-pair*held)/loading for n,v in budget.items()}
        stress = {}
        for pct in (0,4,6):
            normal = face*(1-pct/100.)
            cost = pair*held+normal*loading
            stress[str(pct)] = dict(cost=cost,net=[v-cost for v in gate['worst']],
                max_pair_cny=(gate['cap4']-normal*loading)/held,
                margin_after_cost_up_one=gate['cap4']-cost*1.01)
        # Price-only reality check on a seven-day pair. Do not count
        # pairs as unique stock, and do not treat a pass as an invoice.
        ww = [(x,d) for x,d in prints if x.title==WW and x.raw+x.err<=ceiling]
        pairs = [(x.face_usd+y.face_usd)*e.FX for (x,d),(y,t) in combinations(ww,2)
                 if abs((d-t).days)<=days and not x.overlaps(y)]
        audit = dict(eligible_by_wear=len(ww),pairs=len(pairs),
                     best_pair_cny=min(pairs,default=None),
                     within_6pct_cap=sum(v<=stress['6']['max_pair_cny'] for v in pairs))
        study[format(ceiling,'.2f')] = dict(ordinary=face,pair_cny=pair,history=audit,
            mean=[z['mean_range'][0]+.076,z['mean_range'][1]+ceiling/5],
            inputs=z['material_counts'],sites=z['sources'],days=days,
            max_eight_cny=caps,cut={n:1-v/face for n,v in caps.items()},stress=stress)
    return study


def archived(args):
    """Same thirteen-source observations and precedence as frontier315.run."""
    (root,depth,first,second,eco,extra,expansion,more,cz,
     b4,b2,delta,legacy,spots,original,independent,recent) = args
    schema,groups = e.old.lab.scope(root)
    def money(rows,sites=f.CASH):
        return e.old.v.intake(rows,groups,schema,sites)
    common = f.r.intersection(*(f.r.read_panel(z,groups,schema)[0] for z in (first,second)))[1]
    earlier = money([u for k in ('late','extra') for u in legacy[k]
                     if u[0].rsplit(' (',1)[0] in groups])
    public,_ = e.old.lab.c.parse_new(spots,groups,schema)
    local = money([[n,raw,p/e.FX,t] for n,raw,p,t in eco+cz],{'ECO'})
    cash = (common+local+money(extra)+money(expansion)+money(more)+earlier+
            [x for x in public if x.source!='W' and not x.source.endswith('-BR')])
    offers = e.prepare({**{n:b2[n] for n in e.old.NAMES},**b4,**delta})[0]
    eco_book = e.book({n:[] for n in offers},offers,'eco')
    wax = e.old.v.order_depth(f.r.s.rv.validate(depth,True))
    return cash,f.select_book(eco_book,wax),f.parse_sales(original+independent+recent,groups,schema,27)


def scenario(panel, blocks, **kw):
    """The center-only relaxation is an independent bound on segmentation.
    Compare optimal values, never use its potentially unsafe basket.
    """
    stats = {}
    z, items = best(panel,blocks,stats=stats,**kw)
    if z is None:
        return None
    center,_ = best(panel,blocks,centered=True,**kw)
    if not center or center['margin']<z['margin']-1e-6:
        raise ArithmeticError('invalid center bound')
    return dict(**z,search=stats,center_gap=center['margin']-z['margin'])


def run(old, asks, domestic, recent, raw, more):
    root = old[0]
    schema,groups,outputs = catalog(root,FIVE+f.ORDER)
    new = {g:outputs[g] for g in FIVE}
    if any(sorted(outputs[g])!=sorted(f.r.s.EX[g]) for g in f.ORDER):
        raise ValueError('archive output changed')
    base,book,past = archived(old)
    def local(lines):
        return e.old.v.intake([[n,w,p/e.FX,site] for n,w,p,site in lines],
                              groups,schema,{'ECO'})
    def unique(rows):
        return e.old.lab.i.unique_to(rows,[])
    add = e.old.v.intake(asks,groups,schema,{'Land','LIS'})+local(domestic)
    if {x.group for x in add}!=set(FIVE):
        raise ValueError('incomplete five')
    more_asks = local(more['asks'])
    fresh,counts = unique(add)
    joint,stats = unique(base+add+more_asks)
    prints = f.parse_sales(recent,groups,schema,27)
    last = [(x,d) for x,d in past+prints if 0<=(f.ASOF-d).days<=6]
    if set(book)&set(raw):
        raise ValueError('duplicate exit ladders')
    blocks = tiles(outputs,raw,True,fixed=book)
    only = tiles(new,raw,True)
    plain = tiles(new,raw,False)
    peer = f.Replay(fresh,[])
    main = f.Replay(joint,last,end=f.ASOF)
    prior = f.Replay(unique(base)[0],[(x,d) for x,d in past if d.day>=21],end=f.ASOF)
    old_tiles = tiles({g:outputs[g] for g in f.ORDER},{},False,fixed=book)
    input_bids = {t:more['books'][t] for t in [AUG,WW,BS]}
    limits = bids(input_bids)
    subset = {g:outputs[g] for g in (GA,CS)}
    paired = {t:v for t,v in {**raw,**more['books']}.items()
              if any(t.startswith(n+' (') for group in subset.values() for n,_,_ in group)}
    domestic_exits = tiles(subset,paired,False)
    same_venue = unique([x for x in add+more_asks if x.source=='ECO'])[0]
    aggregated = dict(note='Offline scenarios only. No live order, observed fill or guaranteed profit.',
        screening=dict(new=counts,combined=stats,extra=len(more_asks),new_ask_names=len(set(x.title for x in add)),
            new_bids=sum(map(len,raw.values())),new_outputs=len(raw),
            restricted=sum(bool(v[3]) for rr in raw.values() for v in rr),
            sales_old=len(past),sales_new=len(prints),recent=len(last),
            recent_new=sum(d.day>=21 for _,d in prints),
            current_venues={t:v[0][1] for t,v in book.items() if len(v)>=5}),
        five_plain=scenario(peer,plain),five_limited=scenario(peer,only),
        prior_eight=scenario(prior,old_tiles,k=2),
        exit_limits=dict(premium_cny=limits,
            eligible={n:dict(total=len(v),matching=sum(
                 x.face_usd*e.FX<=limits[n] and (n!=AUG or x.raw+x.err<=.23) for x in v))
                 for n in limits for v in [[x for x,d in prints+past if x.title==n]]},
            pair_budget=pair_budget(joint,domestic_exits,limits,prints=past+prints),
            robust=passive(joint,domestic_exits,limits),
            generous=passive(joint,domestic_exits,limits,optimistic=True),
            eco_only=passive(same_venue,domestic_exits,limits)),
        all_thirteen={str(k):scenario(main,blocks,k=k) for k in (0,1,2,10)},
        best_q3=scenario(main,blocks,k=2,rank=3,only_q3=True),
        no_1612_families=scenario(main,blocks,k=2,exclude=lambda x:x.group in e.G4),
        cuts={}, stress={})
    # The full-month window is a ceiling on this sample, not a timeline.
    # Keep seven-day pair exclusions, but waive all extra wait on prints.
    month = f.Replay(joint,past+prints)
    aggregated['december_upper'] = dict(
        two_q3=scenario(month,blocks,k=2,rank=3,only_q3=True),
        two_joint=scenario(month,blocks,k=2),
        any_without_1612=scenario(month,blocks,k=10,exclude=lambda x:x.group in e.G4))
    bound = InboundBound(joint,limits)
    optimistic = {'note':'At most two theoretical arrivals. Perfect wear, no extra hold, all 13 families. No inventory.'}
    for pct in (0,4,6):
        bound.reprice(1.-pct/100.)
        optimistic[str(pct)] = dict(joint=scenario(bound,blocks,k=2),
                                    third=scenario(bound,blocks,k=2,rank=3,only_q3=True))
    optimistic['joint_cut'] = discount(bound,blocks,2,4)
    optimistic['third_cut'] = discount(bound,blocks,2,3,only_q3=True)
    aggregated['arrival_upper'] = optimistic
    for tag,kwargs in [('q3_only',dict(rank=3,only_q3=True)),('q23',dict(rank=3)),
                       ('q234',dict(rank=4)),('exactly_two',dict(rank=4,exact=True))]:
        aggregated['cuts'][tag]=discount(main,blocks,2,**kwargs)
    for pct in (4,6):
        main.reprice(1-pct/100)
        aggregated['stress'][str(pct)]=dict(joint=scenario(main,blocks,k=2),
            exactly_two=scenario(main,blocks,k=2,exact=True),
            third=scenario(main,blocks,k=2,rank=3,only_q3=True))
    main.reprice(1.)
    return f.r.audit.rounded(aggregated)


if __name__=='__main__':
    if len(sys.argv)!=23:
        raise SystemExit('Use the 17 frontier315 inputs then ASKS DOMESTIC SALES BIDS FOLLOWUP')
    root,depth,first,second,*rest = sys.argv[1:]
    def read(p):
        return Path(p).read_text(encoding='utf-8-sig')
    data = [root,json.loads(read(depth)),*(list(map(json.loads,read(p).splitlines()))
            for p in (first,second)),*(json.loads(read(p)) for p in rest)]
    print(json.dumps(run(data[:17],*data[17:]),ensure_ascii=False,allow_nan=False,indent=2))
