"""Read-only research loop. Days/tiers never share stock or prices. No live API."""
import argparse
from bisect import bisect_right
from collections import Counter
from dataclasses import asdict
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import tempfile
from time import perf_counter
from zipfile import ZipFile

import numpy as np
import scipy
from scipy.optimize import minimize_scalar
import costbatch as batch
import costscreen as cs

GROUPS = cs.s.ab.GROUPS
FEE = cs.CARD.fixed + cs.CARD.site
TOL = 5e-6
# The first screen uses the less demanding of the two breakpoints before
# fixed fees. Below 1, the batch cannot benefit. Below FEE, cash cannot benefit.
# This implementation uses resolve's $1 pruning contract and checks FEE >= 1.
BASIS = batch.SHARED


def gate(ranks, *, certain=True, limits=None, confirmed=False):
    """One fixed basket only; ranks are net after the chosen costs, not prices."""
    if not certain or len(ranks) != 3:
        return 'review_data'
    first, second, third = ranks
    present = [x for x in ranks if x is not None]
    if (not present or present != list(ranks[:len(present)])
            or any(type(x) not in (float, int) or not math.isfinite(x) for x in present)
            or any(a < b for a, b in zip(present, present[1:]))):
        return 'review_data'
    if first <= 0 or (third is not None and third <= 0) or (second is not None and second <= 0):
        return 'stop_for_these_prices'
    if first < 1 or (second is not None and second < 1):
        return 'watch_below_target'
    if third is None:
        return 'missing_depth'
    if limits is not True or confirmed is not True:
        return 'review_costs_risk_and_delivery'
    return 'independent_review_only'


def check_pick(pick, keys, rows, exits, book):
    """Rebuild wear, outputs and cash from actual row indices, not MILP credits."""
    if len(keys) != 10 or len(set(keys)) != 10:
        raise ValueError('stock reused')
    mix = Counter(g for g, _ in keys)
    if max(mix.values()) > 6 or mix != pick['mix'] or set(mix) & {'Arabesque','Prisma 2'}:
        raise ValueError('mix')
    paid = Counter()
    wear = []
    for g, i in keys:
        a, b, w, _ = rows[g][i]
        if not (0 <= i < len(rows[g]) and 0 <= w <= 1 and 0 < min(a,b) < math.inf):
            raise ValueError('input')
        paid['W' if a <= b else 'Market'] += min(a,b)
        wear.append(w)
    mean = math.fsum(wear)/10
    legs = {}
    for g, qty in mix.items():
        for skin, a, b in exits[g]:
            value = a + (b-a)*mean
            edges = cs.l.ro.EDGES[1:-1]
            grade = bisect_right(edges, value)
            if min(abs(value-edge) for edge in edges) < cs.l.ro.GUARD-1e-12:
                raise ArithmeticError('unsafe wear')
            title = skin+' ('+cs.l.ro.GRADES[grade]+')'
            if title in legs or not book.get(title) or not 0 < book[title][0] < math.inf:
                raise ValueError('exit')
            legs[title] = (qty/(10*len(exits[g])), book[title][0])
    gross = math.fsum(p*q for p,q in legs.values())
    if (abs(mean-pick['mean']) > 1e-10 or abs(gross-pick['top_gross']) > TOL
            or set(paid) != set(pick['paid'])
            or any(abs(amount-pick['paid'][k]) > TOL for k,amount in paid.items())
            or abs(math.fsum(p for p,q in legs.values())-1) > 1e-9
            or abs(gross*BASIS.sell-sum(paid.values())*BASIS.buy-pick['relaxed']) > TOL):
        raise ArithmeticError('independent reprice mismatch')
    income = gross*cs.CARD.sell
    net = income-cs.CARD.cost(paid.values())
    # Independent cash flow, including unused minimum deposit.
    cash = 0.
    change = 0.
    for price in paid.values():
        deposit = max(5.,price)
        cash += (deposit*1.039+.35)*cs.CARRY
        change += deposit-price
    second_check = ((gross*.98+change)*.985-1.)*.99-cash
    if abs(net-second_check) > TOL or net > pick['relaxed']-FEE+TOL:
        raise ArithmeticError('cash mismatch')
    return dict(cash=net, legs=legs, paid=dict(paid), mean=mean, mix=dict(mix),
                output_below_floor=sum(p for p,q in legs.values() if q*.9506*.98 < 12.))


def compact(source, windows, limit=8):
    """Upper bound on aggregate surplus over $1/basket for any disjoint W batch.

    For slope t, replace each collection's per-item credit by its best
    credit+t*endpoint over all possible windows. Subtract t*wear from
    each item. The sum of these corrections is nonnegative within every
    feasible contract. Keep at most 6*n per group, then the best 10*n.
    When a fixed slope yields nonpositive surplus, all larger n also fail:
    their fractional solution can be scaled down to n, and the smaller
    selection polytope is integral (partition caps plus total count).
    Only evaluated slopes matter, never the optimizer's success flag.
    """
    grouped = {}
    for k,(p,w,_) in source.items():
        bands = [(v['credits'][k],v['lo'],v['hi']) for v in windows if k in v['credits']]
        if bands:
            grouped[k] = p,w,bands
    caps = []
    for n in range(1,limit+1):
        if sum(min(6*n,len(p)) for p,_,_ in grouped.values()) < 10*n:
            return caps
        def at(t):
            blocks = []
            for p,w,bands in grouped.values():
                c = max(v+t*(hi if t >= 0 else lo) for v,lo,hi in bands)
                k = min(6*n,len(p))
                blocks.append(c-np.partition(p+t*w,k-1)[:k])
            top = np.partition(np.concatenate(blocks),-10*n)[-10*n:]
            return math.fsum(top)*BASIS.buy-n
        base = at(0.)
        best = base
        if best+TOL*n > 0:
            guess = minimize_scalar(at, method='bounded', bounds=(-10000,10000),
                                    options={'xatol':1e-7})
            best = min(base, at(guess.x))
        if not math.isfinite(best):
            raise ArithmeticError('invalid batch bound')
        caps.append(best+TOL*n)
        if caps[-1] < 0:
            return caps
    return None  # unresolved tail, never a cutoff


def stress(source, windows, winner):
    """Frozen stock. Re-evaluate upper bounds in ALL still possible bands."""
    curves = cs.curves(source)
    def bound(drop=None, cut=None):
        best = -math.inf
        for v in windows:
            parts = []
            for k,names in v['names'].items():
                if k == drop:
                    continue
                credit = v['credits'][k]
                if cut in names:
                    credit -= .08*winner['legs'][cut][1]*BASIS.sell/(10*len(names)*BASIS.buy)
                parts.append(credit-curves[k])
            if len(parts)<2:
                continue
            values = np.concatenate(parts,axis=1)
            if values.shape[1]<10:
                continue
            top = np.partition(values,-10,axis=1)[:,-10:]
            z = top.sum(axis=1)+10*cs.SLOPES*np.where(cs.SLOPES>=0,v['hi'],v['lo'])
            best = max(best,float(z.min())*BASIS.buy-FEE+TOL)
        # Omitted bands were already nonpositive. Do not attribute a
        # negative maximum of the active bands to the entire universe.
        return None if best == -math.inf else best
    def shock(title, p, q):
        fixed = winner['cash']-.08*p*q*BASIS.sell
        cap = bound(cut=title)
        if cap is None or cap < fixed-TOL:
            raise ArithmeticError('stress bound below witness')
        return dict(fixed=fixed,active_upper=cap,
                    verdict='stopped' if cap<0 else ('survives' if fixed>TOL else 'open'))
    return dict(removal_active_upper={g:bound(drop=g) for g in winner['mix']},
                one_output_minus_8pct={k:shock(k,p,q) for k,(p,q) in winner['legs'].items()})


def tier(rows, exits, book):
    if FEE < 1 or not rows or set(rows) != set(exits) or not book:
        raise ValueError('unsupported fee or incomplete panel')
    if any(not x or not math.isfinite(x[0]) or x[0]<=0 for x in book.values()):
        raise ValueError('invalid top')
    pool = dict(cs.prices(rows,'pooled_bound'))
    if len(pool)<2:
        raise ValueError('missing supply')
    windows = sorted(cs.envelopes(pool,exits,book,BASIS),key=lambda v:-v['cap'])
    if not windows or any(not math.isfinite(w['cap']) for w in windows):
        raise ValueError('no priceable bands or nonfinite bound')
    active = [w for w in windows if w['cap']>=1.]
    tested = rejected = 0
    alive = []
    best = None
    best_upper = 1.+TOL
    for v in active:
        # The remaining bands still enter the batch bound and shocks.
        if best and v['cap'] <= best['cash']+FEE:
            alive.append(v)
            continue
        checks = []
        def verify(pick, indices):
            checks.append(check_pick(pick,indices,rows,exits,book))
        x = cs.resolve(rows,pool,book,v,BASIS,review=verify)
        tested += 1
        if x is None:
            rejected += 1
            continue
        if len(checks)!=1:
            raise ArithmeticError('missing independent witness')
        best_upper = max(best_upper,x['relaxed']+TOL)
        if best is None or best['cash'] < checks[0]['cash']:
            best = checks[0]
        alive.append(v)
    upper = min(windows[0]['cap'],best_upper)-FEE
    if best and best['cash'] > upper+TOL:
        raise ArithmeticError('winner exceeds upper')
    if abs(upper)<=TOL or (best and min(abs(best['cash']),abs(best['cash']-1.))<=TOL):
        action = 'review_boundary'
    elif upper < 0:
        action = 'stop_for_these_prices'
    elif not best or (best['cash']<=0 or best['cash']<1<=upper):
        action = 'refine_venue_cost'
    else:
        action = gate([best['cash'],None,None])
    scenarios = stress(pool,alive,best) if best and best['cash']>0 else None
    if scenarios is not None:
        scenarios['stress_model_upper'] = max(v['cap'] for v in cs.envelopes(pool,exits,book,cs.l.LEGACY))
    if best:
        best['ranks'] = [best['cash'],None,None]
        best['min_net_gain_to_target'] = max(0.,1.-best['cash'])
    bounds = []
    if alive:
        bounds = compact(dict(cs.prices(rows,'W')),alive)
    # If the cheap certificate fails, request the original per-window solver.
    excess = None if bounds is None else max([0.]+bounds)
    return dict(items=sum(map(len,rows.values())), windows=len(windows),
                over_zero=sum(w['cap']>=FEE for w in windows),
                over_one=sum(w['cap']>=1.+FEE for w in windows),
                pre_fixed=len(active), checked=tested, ruled_out=rejected,
                first_upper=upper, action=action, witness=best, stress=scenarios,
                batch_caps=bounds, upper_excess=excess)


def encode(value):
    return json.dumps(value,sort_keys=True,allow_nan=False,ensure_ascii=False,
                      separators=(',',':')).encode('utf8')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def binding(folder, code):
    if code not in ('A','B','C','D'):
        raise ValueError('unsupported panel')
    lab = Path(__file__).resolve().parent
    files = [p for d in (lab,lab.parent/'app') for p in sorted(d.glob('*.py'))
             if not p.name.startswith('test')]
    model = dict(policy=[asdict(cs.CARD),asdict(BASIS),GROUPS,cs.s.ab.EXCLUDE,
                         cs.l.ro.GUARD,cs.SLOPES.tolist(),FEE,TOL],
                 runtime=[sys.version,np.__version__,scipy.__version__],
                 code=[digest(p.read_bytes()) for p in files])
    root = 'PYCSON_'+('313' if code=='D' else '312')+'_replay'
    with ZipFile(folder/(root+'.zip')) as z:
        def member(name):
            full = root+'/'+name
            if z.namelist().count(full)!=1 or z.getinfo(full).file_size>40000000:
                raise ValueError('unexpected or duplicate member')
            return digest(z.read(full))
        shared = [digest(encode(model)),code,member('app/schema.json'),
                  member('lab/pair312'+code+'.gz')]
        return {g:digest(encode(shared+[g,member('lab/'+code+'312_'+g+'.gz')])) for g in GROUPS}


def write_json(path, value):
    data = encode(value)+b'\n'
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        tmp = Path(f.name)
        f.write(data)
    try:
        os.replace(tmp,path)
    finally:
        tmp.unlink(missing_ok=True)


def cached(path, key):
    try:
        data=json.loads(path.read_bytes())
        row=data['row']
        if data['key']==key and data['check']==digest(encode([key,row])) and row['windows']>0:
            return row
    except (OSError,TypeError,KeyError,ValueError):
        pass
    return None


def decide(tiers):
    if set(tiers)!=set(GROUPS):
        raise ValueError('incomplete coverage')
    if any(r['upper_excess'] is None or not math.isfinite(r['upper_excess'])
           or r['upper_excess']<0 or not math.isfinite(r['first_upper']) for r in tiers.values()):
        raise ArithmeticError('unresolved tier')
    summary = {g:{'upper_excess':row['upper_excess'],'method':row['method']}
               for g,row in tiers.items()}
    verdict = batch.classify({},summary)
    if abs(verdict['shortfall'])<=TOL:
        verdict['action']='review_boundary'
    if any(x['action']=='review_boundary' for x in tiers.values()):
        action='review_boundary'
    elif any(x['action']=='refine_venue_cost' for x in tiers.values()):
        action='refine_venue_cost'
    elif any(x['action']=='missing_depth' for x in tiers.values()):
        action='missing_depth'
    elif any(x['first_upper']>=1.-TOL for x in tiers.values()):
        action='review_boundary'
    elif any(x['action']=='watch_below_target' for x in tiers.values()):
        action='watch_below_target'
    else:
        action='stop_for_these_prices'
    return dict(single=action,batch=dict(tiers=summary,verdict=verdict))


def run(folder, code='D', cache=None):
    start = perf_counter()
    keys = binding(folder,code)
    results = {}
    todo = []
    hits = 0
    for g,key in keys.items():
        path = cache/(key+'.json') if cache else None
        row = cached(path,key) if path else None
        if row is None:
            row = tier(*cs.load(folder,code,g))
            row['method']='compact'
            todo.append(g)
        else:
            hits+=1
        results[g]=row
    # More expensive per-band solve only if the quick bound cannot close.
    for g in sorted(results,key=lambda g:results[g]['upper_excess']
                    if results[g]['upper_excess'] is not None else math.inf,reverse=True):
        row=results[g]
        if (all(r['upper_excess'] is not None for r in results.values())
                and sum(r['upper_excess'] for r in results.values())<FEE-TOL):
            break
        if row['method']=='compact' and row['upper_excess']!=0:
            exact=batch.audit(*cs.load(folder,code,g))['upper_excess']
            if not 0 <= exact < math.inf:
                raise ArithmeticError('invalid batch result')
            row['upper_excess']=min(row['upper_excess'],exact) if row['upper_excess'] is not None else exact
            row['method']='refined'
            if g not in todo:
                todo.append(g)
    decision=decide(results)
    if binding(folder,code)!=keys:
        raise RuntimeError('source changed mid-review')
    if cache:
        for g in todo:
            key,row=keys[g],results[g]
            write_json(cache/(key+'.json'),dict(key=key,row=row,check=digest(encode([key,row]))))
    return dict(panel=code,scope='historical rank one only',tiers=results,
                cache_hits=hits,elapsed_s=perf_counter()-start,**decision)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('folder',type=Path)
    ap.add_argument('out',type=Path)
    ap.add_argument('--code',default='D',choices=list('ABCD'))
    ap.add_argument('--cache',type=Path)
    args=ap.parse_args()
    try:
        result=run(args.folder,args.code,args.cache)
    except Exception as error:
        write_json(args.out,dict(panel=args.code,single='review_data',error=type(error).__name__))
        raise
    write_json(args.out,result)
    print(result['single'],result['batch']['verdict']['action'],result['cache_hits'],result['elapsed_s'])
