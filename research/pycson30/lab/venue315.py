"""Offline exit diversification. Distinct venue ranks are NOT observed order depth.

Run on private inputs only. Output is aggregate unless --detail is requested.
All prices are in USD. No API access and no simulated fill is a holding.
"""
from collections import Counter, defaultdict
from dataclasses import replace
import json
import math
from pathlib import Path
import re
import sys

import focus315 as f
i, s = f.intake, f.s
DAY = i.dt.date(2026, 12, 27)
ALT = {'Chroma 2': 8, 'Prisma': 2}
SIX = {'CS20': 6, 'Prisma': 4}
# Scenario multipliers only. They include exchange and withdrawal allowances.
RATES = {'Buff163': .975*.99*.99, 'CSFloat': .98*.975*.99,
         'White Market': .95*.97*.99, 'ECOSteam': .989*.99,
         'Market.CSGO': .95*.96*.99, 'DMarket': .95*.98*.99,
         'Waxpeer': s.C.sell}


def net(site, gross):
    if type(gross) not in (float, int) or not 0 < gross < 1e6:
        raise ValueError('positive quote required')
    if site == 'YouPin898':
        return f.domestic_net(gross*s.st.FX, s.st.FX)
    if site not in RATES:
        raise ValueError('unpriced venue')
    return max(0., gross*RATES[site]-(s.C.fixed if site == 'Waxpeer' else 1.))


def merge(feeds):
    """Take the lower of conflicting relays. Quantity is never split into orders."""
    prices = defaultdict(dict)
    for feed in feeds:
        for n, entry in feed.items():
            if entry['recency'] != 'today':
                continue
            for k, p, qty in entry['orders']:
                if k == 'Steam Market' or qty == 0:
                    continue
                if qty is not None and (type(qty) != int or qty < 0):
                    raise ValueError('quantity')
                net(k,p)
                prices[n][k] = min(prices[n].get(k,p),p)
    return dict(prices)


def rank_sites(prices, exclude=(), stress=None):
    if stress is not None and not 0 < stress <= 1:
        raise ValueError('stress')
    return {n:sorted(((net(k,p) if stress is None else max(0.,stress*p-1.), k)
                      for k,p in d.items() if k not in exclude),reverse=True)
            for n,d in prices.items()}


def order_depth(book):
    return {n:[(p*s.C.sell-s.C.fixed,'Waxpeer') for p in seq] for n,seq in book.items()}


def score(weights, ladder, spend, rank):
    if not math.isclose(sum(weights.values()),1.) or not 1 <= rank <= 5:
        raise ValueError('weights or rank')
    if any(len(ladder.get(n,())) < rank for n in weights):
        return None
    return sum(w*ladder[n][rank-1][0] for n,w in weights.items())-spend


def missing_floor(weights, ladder, spend, rank):
    gap = [n for n in weights if len(ladder.get(n,())) < rank]
    if len(gap) != 1 or len(ladder.get(gap[0],())) != rank-1:
        return None
    k, = gap
    rest = sum(w*ladder[n][rank-1][0] for n,w in weights.items() if n != k)
    return k, max(0.,(spend-rest)/weights[k])


def intake(asks, groups, schema, source):
    # Price interpretation and precision are explicit, including 4-place
    # abbreviated Waxpeer rows and truncation at the last displayed digit.
    pack = []
    for n,raw,p,site in asks:
        if site not in source or not re.fullmatch(r'0\.[0-9]{4,17}',raw):
            raise ValueError('unrecognised input')
        if type(p) not in (float,int) or not .001 <= p <= 1e6:
            raise ValueError('ask')
        title, gr = n.rsplit(' (',1)
        if not gr.endswith(')') or not title.startswith('StatTrak™ '):
            raise ValueError('grade')
        idx = s.rv.L.ro.GRADES.index(gr[:-1])
        a,b = schema[title]
        u,v = s.rv.L.ro.EDGES[idx:idx+2]
        value,err = float(raw),10.**(2-len(raw))+s.TOL
        if value-err < max(u,a) or value+err >= min(v,b):
            raise ValueError('ambiguous float')
        wallet = site == 'W'
        pack.append(i.Incoming(n,groups[title],'W' if wallet else 'proxy',
                               p if wallet else p*(1+i.PUBLIC),
                               (value-a)/(b-a),err/(b-a),value,err,False,site,DAY,p))
    return pack


def scenarios(ladder, rank):
    # The earlier solver multiplies the book by C.sell. Feed already-net
    # units by undoing that multiplier. Restore the solver's constant C.fixed
    # in *profit*, never in the concentration numerator or the bid itself.
    b = {n:[p/s.C.sell for p,_ in seq[:5]] for n,seq in ladder.items()
         if len(seq)>=rank and seq[2][0]>=12}
    seen = set()
    for _,_,active in s.rv.L.windows(s.EX,b,rank,True,allow_single=True):
        titles = tuple(sorted(t for pair in active.values() for t in pair))
        if titles not in seen:
            seen.add(titles)
            yield {n:b[n] for n in titles}


def evaluate(run, sub, ladder, detail=False):
    z,chosen = run
    mix = z['mix']
    groups = s.groups(sub)
    weights = {n:c/(10*len(groups[g][2])) for g,c in mix.items() for n in groups[g][2]}
    spend = z['cost']-s.C.fixed
    q = [score(weights,ladder,spend,r) for r in range(1,5)]
    # Independent invoice, including min top-up if the wallet is activated.
    w = sum(x.face_usd for x in chosen if x.venue == 'W')
    bill = (s.C.cost([w])-s.C.fixed if w else 0.)
    bill += sum(x.face_usd*(1.028*i.r.carry(7) if x.marked else 1.02*s.HOLD)
                for x in chosen if x.venue != 'W')
    if abs(bill-spend)>1.e-6 or any(
            (a is None)!=(b is None) or (a is not None and abs(a-b-s.C.fixed)>1.e-6)
            for a,b in zip(q,z['q'])):
        raise ArithmeticError('net or invoice mismatch')
    peak = max(w*ladder[n][2][0] for n,w in weights.items())/(q[2]+spend)
    if peak > .45000001 or abs(peak-z['peak'])>1.e-6:
        raise ArithmeticError('net concentration')
    out = dict(mix=mix,materials=z['materials'],weights=weights,spend=spend,net=q,
               peak=peak,loss3=sum(w for n,w in weights.items() if ladder[n][2][0]<spend),
               mean=z['mean'],room=z['room'],past=z['printed'],past_cost=z['printed_paid'],
               ordinary=spend-z['printed_paid'],sources=dict(Counter(x.source for x in chosen)),
               fourth_floor=missing_floor(weights,ladder,spend,4))
    if detail:
        out['lots'] = [[x.title,x.raw,x.face_usd,x.source,str(x.day)] for x in chosen]
    return out


def search(rows, ladder, rank=3, history=(), cap=0, forced=None,
           require=False, detail=False, titles=None):
    if rank not in (3,4) or not 0 <= cap <= 2:
        raise ValueError('rank or cap')
    best,high = None,-math.inf
    for sub in scenarios(ladder,rank):
        if titles is not None and not set(titles) <= sub.keys():
            continue
        if forced and not set(forced) <= s.groups(sub).keys():
            continue
        run = i.optimize(rows,list(history),sub,cap=cap,guard=True,rank=rank,
                         forced=forced,require_prior=require)
        if run:
            q = run[0]['q']
            margin = min(q[1]-1.,q[rank-1])
            if margin > high:
                best,high = evaluate(run,sub,ladder,detail),margin
    return best


def stress(z, prices):
    w,paid = z['weights'],z['spend']
    venues = sorted({v for n in w for v in prices[n]})
    local = {n:prices[n] for n in w}
    def q(ladder):
        return [score(w,ladder,paid,r) for r in (2,3,4)]
    q2,q3,q4 = z['net'][1:]
    cuts = {k:q(rank_sites(local,[k])) for k in venues}
    constrained = rank_sites(local,stress=.9)
    return dict(drop=cuts,uniform=q(constrained),
                limit3=min(q2-1,q3),limit4=None if q4 is None else min(q2-1,q3,q4),
                shock1=[None if v is None else (v+paid)*.99-paid for v in (q2,q3,q4)])


def budget(z, padding=0.):
    """Keep the exact historical anchor float(s), vary only their total face price."""
    if not z or not z['past']:
        return None
    q2,q3,q4 = z['net'][1:]
    if q4 is None:
        return None
    factor = 1.028*i.r.carry(7)
    return dict(buffer=padding, margin=min(q2-1,q3,q4),
                cap3=(z['past_cost']+min(q2-1,q3))/factor,
                cap4=(z['past_cost']+min(q2-1,q3,q4))/factor,
                cap4_down1=(z['past_cost']+min((q+z['spend'])*.99-z['spend']-r
                            for q,r in [(q2,1),(q3,0),(q4,0)]))/factor)


def pad(rows, padding):
    if not 0 <= padding < .1:
        raise ValueError('padding')
    return [replace(x,uncertainty=x.uncertainty+padding) for x in rows]


def extra_checks(cases, cross, rows, dated, spot, prices, detail):
    target = cases['x4_0']
    if not target or target['mix'] != ALT:
        return
    titles = target['weights']
    def alt(pool,prior,count):
        return search(pool,cross,4,prior,count,ALT,True,detail,titles)
    for count in (1,2):
        z = cases['alt'+str(count)]
        if not z:
            continue
        z['threshold'] = budget(z)
        y = alt(pad(rows,.002),pad(dated,.002),count)
        cases['reserve'+str(count)] = y
        if y:
            y['threshold'] = budget(y,.002)
            y['room'] += .002
            y['stress'] = stress(y,prices)
    # Exercise an independent minimum fee per activated cash source.
    # Reoptimize single sources: reusing today's pooled solution overstates cost.
    for count in (0,2):
        both = alt(spot,dated,count)
        singles = [alt([x for x in spot if x.source==k],dated,count) for k in ('LIS','Land')]
        choices = [v for v in [both]+singles if v]
        if choices:
            def fees(v):
                return .35*len(v['sources'])
            y = min(choices,key=lambda z:z['spend']+fees(z))
            cases['flat'+str(count)] = dict(sources=y['sources'],spend=y['spend']+fees(y),
                                         net=[v-fees(y) for v in y['net']],extra=fees(y))


def research(base, schema, book, prior, feed, detail=False):
    gr = {x.name:x.group for x in base}
    all_rows = intake(feed['cash'],gr,schema,{'LIS','Land'})
    spot,stats = i.unique_to(all_rows,[])
    wax = intake(feed['wallet'],gr,schema,{'W'})
    add,wstats = i.unique_to(wax,all_rows)
    rows = spot+add
    dated,hstats = i.unique_to([x for x in prior if 0 <= (DAY-x.day).days <= 6],all_rows+wax)
    prices = merge(feed['exits'])
    cross,strict = rank_sites(prices),order_depth(book)
    cases = {}
    def save(key, ladder=cross, count=0, inputs=rows, **kw):
        out = search(inputs,ladder,history=dated if count else [],cap=count,detail=detail,**kw)
        if out and ladder is cross:
            out['stress'] = stress(out,prices)
        cases[key] = out
        return out
    for key,ladder in [('w',strict),('x',cross)]:
        for num in [0,2]:
            save(key+'532_'+str(num),ladder,num,forced=f.MIX,titles=f.WEIGHTS)
            for rank in (3,4):
                save(key+str(rank)+'_'+str(num),ladder,num,rank=rank)
        save(key+'64',ladder,forced=SIX,titles=[n for g in SIX for n in s.groups(book)[g][2]])
    best = cases['x4_0']
    if best and best['mix'] == ALT:
        for count in (1,2):
            save('alt'+str(count),count=count,forced=ALT,rank=4,require=True,titles=best['weights'])
    segregated = []
    for k in ('LIS','Land'):
        src = [x for x in all_rows if x.source==k]
        other = [x for x in all_rows if x.source!=k]
        segregated.extend(i.unique_to(src,other)[0])
        save(k+'_532',inputs=i.unique_to(src,[])[0],forced=f.MIX,titles=f.WEIGHTS)
        save(k+'_alt',inputs=i.unique_to(src,[])[0],forced=ALT,rank=4,
             titles=best['weights'] if best else None)
    save('separate',inputs=segregated+add,rank=4)
    save('no_wallet',inputs=spot,rank=4)
    save('stress4',rank_sites(prices,stress=.90),rank=4)
    save('stress3',rank_sites(prices,stress=.90))
    extra_checks(cases,cross,rows,dated,spot,prices,detail)
    if book:
        unshifted = i.optimize(rows,[],book,cap=0,guard=True)
        if unshifted:
            z,_ = unshifted
            cases['old_rule'] = dict(mix=z['mix'],net=z['q'],spend=z['cost']-s.C.fixed)
    if cases.get('w64') and all(len(cross.get(n,()))>=3 for n in cases['w64']['weights']):
        ladder = cross
        w = cases['w64']
        q = [score(w['weights'],ladder,w['spend'],r) for r in range(1,5)]
        peak = max(p*ladder[n][2][0] for n,p in w['weights'].items())/(q[2]+w['spend'])
        cases['64_check'] = dict(peak=peak,net=q,accepted=peak<=.45)
    return dict(date=str(DAY),status='research_only_not_synchronous',cash=stats,wallet=wstats,
                nonoverlap=len(segregated),sales=hstats,grades=len({x.title for x in rows}),
                cross_outputs=len(prices),legacy_outputs=len(book),cases=cases)


if __name__ == '__main__':
    details = '--detail' in sys.argv
    if details:
        sys.argv.remove('--detail')
    feed = json.loads(Path(sys.argv.pop()).read_text(encoding='utf-8-sig'))
    old,schema,book,base,offers,new,prior,_ = i.inputs()
    print(json.dumps(research(base,schema,book,prior,feed,details),
                     ensure_ascii=False,indent=2,allow_nan=False))
