"""Calendar-separated retrospective stress test. No account data or purchases."""
from collections import defaultdict
from datetime import date
from itertools import combinations
import math
import intake315 as intake

s=intake.s


def cutoff(reference):
    # Earlier indicative face prices, no simulated trade or later buyer data.
    by=defaultdict(dict)
    for row in reference:
        if row.venue not in s.WALLETS or row.marked:raise ValueError('reference')
        seq=by[row.title]
        seq[row.raw]=min(seq.get(row.raw,math.inf),row.face)
    return {n:sorted(v.values())[2] for n,v in by.items() if len(v)>=3}


def select(reference,sales):
    prices=cutoff(reference)
    return [x for x in sales if x.marked and x.venue=='public'
            and x.day in (date(2026,12,24),date(2026,12,25))
            and x.face_usd<=prices.get(x.title,0.)*.96+1e-10]


def evaluate(spot,anchors,book,rank=3,guard=False):
    if (len(anchors)>2 or any(x.venue!='proxy' or x.marked for x in spot)
        or any(x.day not in (date(2026,12,24),date(2026,12,25)) for x in anchors)):
        raise ValueError('wrong time window or stage')
    run=intake.optimize(spot,list(anchors),book,cap=len(anchors),rank=rank,
                        guard=guard,require_prior=True)
    if not run:return None
    z,chosen=run
    if len(anchors)!=sum(x.marked for x in chosen):raise ArithmeticError('slots')
    if anchors:
        other=z['cost']-z['printed_paid']
        def cap(idx,second):
            if z['q'][idx] is None:return None
            profit=min(z['q'][idx],z['q'][1]-1) if second else z['q'][idx]
            available=z['cost']+profit-other
            return math.floor((available/(1.028*intake.r.carry(7))-1.e-7)*1000)/1000
        z['limits']=[cap(2,False),cap(2,True),cap(3,True)]
    return z


def compare(reference,spot,sales,book):
    """A given event must be taken. Other past prints are completely excluded."""
    events=select(reference,sales)
    test=dict(singles=[],pairs=[])
    baseline=evaluate(spot,(),book)
    for n,key in ((1,'singles'),(2,'pairs')):
        for group in combinations(events,n):
            z=evaluate(spot,group,book)
            if z:
                test[key].append(dict(z,improvement=z['q'][2]-baseline['q'][2],
                    across=len(set(x.day for x in group))==2,
                    signatures=[(x.title,x.day.day,x.raw,x.face_usd) for x in group]))
            else:test[key].append(None)
    return dict(base=baseline,**test)


def remainder(spot,events,book,rank=3,goal=0.,guard=False):
    """Smallest uniform saving on the other eight. The two prints remain at
    original cost. Reoptimize the anchors and the other eight at every step.
    A projection only. No wallet venues and no fixed channel fees on spot.
    """
    from dataclasses import replace
    if (not all(x.venue=='proxy' and not x.marked for x in spot) or
            not all(x.day in (date(2026,12,24),date(2026,12,25)) for x in events)
            or not math.isfinite(goal) or goal>0.):
        raise ValueError('spot or goal')
    cut=0.
    for step in range(20):
        rows=[replace(x,face=x.face*(1.-cut)) for x in spot]
        plan=intake.optimize(rows,events,book,cap=2,require_prior=True,rank=rank,guard=guard)
        if plan is None:return None
        z,picks=plan
        margin=z['q'][rank-1]
        if guard:margin=min(margin,z['q'][1]-1.)
        other=(z['cost']-s.C.fixed-z['printed_paid'])/(1-cut)
        if other<=0:raise ArithmeticError('no positive variable bill')
        if abs(margin-goal)<1.e-6 or (not step and margin>goal):
            return dict(cut=cut,other=other,printed=z['printed_face'],margin=margin,mix=z['mix'])
        cut+=(goal-margin)/other
        if cut>=1:return None
        if cut<0:raise ArithmeticError('unexpected negative threshold')
    raise ArithmeticError('no convergence')


def aggregate(report,spot,book):
    totals={}
    fixed={}
    for label in ('singles','pairs'):
        rows=report[label]
        cases=[z for z in rows if z]
        top=max(cases,key=lambda z:z['q'][2],default=None)
        savings=[]
        for z in cases:
            key=tuple(sorted(z['mix'].items()))
            if key not in fixed:
                run=intake.optimize(spot,[],book,cap=0,forced=z['mix'])
                fixed[key]=run[0]['cost'] if run else None
            baseline=fixed[key]
            if baseline is not None:
                savings.append((baseline-z['cost'])/(baseline-s.C.fixed))
        totals[label]=dict(tried=len(rows),filled=len(cases),improved=sum(z['improvement']>1.e-7 for z in cases),
            improved_by_one=sum(z['improvement']>1. for z in cases),comparable=len(savings),
            max_same_mix_reduction=max(savings,default=None),best_net=top['q'] if top else None,
            best_mix=top['mix'] if top else None,
            best_across_days=max((z['q'][2] for z in cases if z['across']),default=None))
    return totals


if __name__=='__main__':
    import json
    _,_,book,base,offers,new,prior,_=intake.inputs()
    reference=[x for x in base if x.venue in s.WALLETS]
    spot=[x for x in base+new if x.venue=='proxy']
    events=select(reference,prior)
    report=compare(reference,spot,prior,book)
    thresholds=[remainder(spot,events,book,rank,goal,guard) for rank,goal,guard in
                ((3,-1.,False),(3,0.,False),(3,0.,True),(4,0.,True))]
    print(json.dumps(dict(events=len(events),spot=len(spot),baseline=report['base']['q'],
                          comparisons=aggregate(report,spot,book),thresholds=thresholds),
                     ensure_ascii=False,allow_nan=False,indent=2))
