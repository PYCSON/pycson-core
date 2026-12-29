"""Snapshot arrivals and retained repricings share the same two fill slots."""
from dataclasses import replace
import time

import cue, join, ten, waxcut, waxscope
from verify import check


def classify(pool,previous,buckets):
    """previous maps each known key to (bucket, old price) or None.
    Never call a re-keyed physical bucket or a disrupted old ID new.
    """
    roles=[]
    for lot in pool:
        if lot.source!='B':continue
        if lot.stable:
            old=previous.get(lot.key)
            if not old or old[0]!=lot.bucket:continue
            if old[1]>lot.cost:
                lot=replace(lot,stable=False,source='cut')
        elif lot.key in previous or lot.bucket in buckets:
            continue
        roles.append(lot)
    return roles


def preflight(a,b,trace,weak):
    """Only decide whether to spend the existing shared recheck."""
    previous={}
    buckets=set()
    pool=[]
    for view in (a,b):
        for k,(name,w,paint,seed,cost,delivery) in view.items():
            shape=join.shape([1,k,cost,w,paint,seed,delivery],{1:name})
            if view is a:
                previous[k]=(shape[2:],cost) if shape else None
                if shape:buckets.add(shape[2:])
            elif shape and (k not in a or a[k][:4]==(name,w,paint,seed)):
                g,x,skin,bits=shape
                pool.append(ten.Lot(k,g,cost,x,k in a,(skin,bits),1,paint,0,0,'B',seed))
    roles=classify(pool,previous,buckets)
    if len(roles)<10 or not 8<=sum(r.stable for r in roles)<len(roles):return False
    books=[waxscope.parse(j,waxscope.pack(j,[trace])[0]) for j in range(4)]
    try:
        return waxcut.choose(roles,books,weak,.16,require_cut=False) is not None
    except ten.Incomplete:
        return False


def lock(db,pin,pool,rows,report):
    """Rebuild from the journal at W1, before reading W2 or later frames."""
    import waxscan as s
    frames,tag=cue.material_hash(db,pin.seq)
    check(tag==pin.key)
    a,b=[join.read_frame('asks',*f[5:7]) for f in (frames[0],frames[-1])]
    names=dict(db.execute('SELECT n,name FROM instrument'))
    previous={};buckets=set()
    for k,item in a.items():
        shape=join.shape(item,names)
        previous[k]=(shape[2:],item[2]) if shape else None
        if shape:buckets.add(shape[2:])
    # A stream-only arrival, an ID with changed paint, or a changed quote
    # after the B check cannot justify this particular snapshot comparison.
    originals={r.key:r for r in pool if r.key in b and r.quote_since==pin.end
               and b[r.key][2]==r.cost and b[r.key][4:6]==[r.paint,r.seed]}
    roles=classify(originals.values(),previous,buckets)
    if len(roles)<10:return None
    picked=s.choose(roles,rows,time.perf_counter()+.8)
    if not picked:return None
    held=sum(r.stable for r in picked)
    cuts=sum(r.source=='cut' for r in picked)
    arrivals=[r for r in picked if r.key not in a]
    check(held in (8,9) and len(arrivals)+held+cuts==10)
    face=sum(r.cost for r in picked)
    g=sum(r.family==0 for r in picked)
    books=s.ladder(rows,sum(r.wear for r in picked)/10)
    model=s.calc(books,g,face)
    if not model['stage']:return None
    report['mix_lock']=dict(held=held,cuts=cuts,new_to_B=len(arrivals),
        retained_only=retained_bound([r for r in originals.values() if r.stable],rows),
        arrival_mills=sum(r.cost for r in arrivals),
        cut_saving_mills=sum(a[r.key][2]-r.cost for r in picked if r.source=='cut'),
        B=model,spans_ms=[])
    # Follow with the original records. Do not mistake a search role for a
    # change of identity, a confirmed listing birth, or a trade.
    return tuple(originals[r.key] for r in picked)


def retained_bound(retained,rows):
    """One-sided only. Relax float, duplicate buckets, concentration and role.
    Use the same W1 bids, not W0 or a later price. No future data or re-lock.
    """
    import waxscan as s
    from fractions import Fraction
    costs=[sorted(r.cost for r in retained if r.family==j) for j in (0,1)]
    options=[]
    for g in range(1,10):
        if len(costs[0])>=g and len(costs[1])>=10-g:
            face=sum(costs[0][:g])+sum(costs[1][:10-g])
            options.append((g,s.purchase_cost(face)))
    if not options:return dict(status='no_retained_mix',count=len(retained))
    best=None
    for _,_,books in s.segments(rows):
        if s.shortage(books):continue
        third=[s.cash(book[3][0],6) for book in books]
        for g,spend in options:
            upper=sum(w*p for w,p in zip((g,g,10-g,10-g),third))/20-spend
            if best is None or upper>best:best=upper
    if best is None:return dict(status='no_named_depth')
    return dict(status='upper_bound_only',count=len(retained),mixes=len(options),
                third_max_usd=round(float(best),6),stage_excluded=best<Fraction(-1))
