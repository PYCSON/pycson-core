"""Negative-only B1 prefix bound. No network, old book, or material selection."""
from fractions import Fraction as F
from itertools import pairwise
from math import ceil
import time
import bands,exposure,verify as v

CAP=F(45,100)
# At a withdrawal rounding jump, the higher gross bid can pay slightly LESS.
JUMP=F('.99')**2/v.FX

def ceiling(p):
    after=p-(15*p+999)//1000
    return (F(after,100)*F('.99')**2/v.FX-1)*F('.99')

def floors(lots):
    # Relax physical collisions and wear, keep families and supplement count.
    sums={}
    for family in (0,1):
        for base in (False,True):
            costs=sorted(r.cost for r in lots if r.family==family and r.base==base)
            sums[family,base]=[sum(costs[:i]) for i in range(min(len(costs),9)+1)]
    out={}
    for g in range(1,10):
        for fills in (1,2):
            for i in range(fills+1):
                counts=(i,g-i,fills-i,10-g-fills+i)
                if all(0<=n<len(col) for n,col in zip(counts,sums.values())):
                    face=sum(col[n] for n,col in zip(counts,sums.values()))
                    out[g]=min(face,out.get(g,face))
    return out

def margin(net,g,face):
    # For each unseen j, w_j*y_j <= .45*R + .55*w_j*JUMP.
    # y_j is the fourth payout, R the weighted sum of all fourth payouts.
    weights=[F(g,20)]*2+[F(10-g,20)]*2
    unseen=weights[len(net):]
    assert len(unseen)<=2
    known=sum(w*y for w,y in zip(weights,net))
    revenue=(known+(1-CAP)*sum(unseen)*JUMP)/(1-CAP*len(unseen))
    spend=(F(face,1000)*F('1.039')+F('.35'))*v.CARRY
    return revenue-spend

def bound(pages,lots,seconds=.12):
    deadline=time.perf_counter()+seconds
    domain=bands.bounds(exposure.PR)
    mapping=bands.mapping(exposure.PR)
    edges=set(domain)
    groups=[]
    trace=[]
    for page in pages:
        rows=page['diagnostic']['rows']
        candidates=[]
        for r in rows:
            if not bands.exposure(r):continue
            span=bands.intersection(r['cond'],mapping[page['goods']],domain)
            if span:
                edges.update(span)
                candidates.append((span,r['user'],r['fen']))
        groups.append(candidates)
        trace.append(dict(rows=len(rows),ids=page['stats']['unique_raw'],
                          eligible_upper=len({u for _,u,_ in candidates})))
    def report(reason,**extra):
        return dict(pages=len(pages),observed=trace,reason=reason,**extra)
    costs=floors(lots)
    if not costs:return report('unknown')
    depth=minimum=False
    best=None
    for lo,hi in pairwise(sorted(edges)):
        if time.perf_counter()>deadline:return report('unknown')
        books=[bands.rank([[u,None,p,1] for (l,h),u,p in group if l<=lo<h])
               for group in groups]
        if min(map(len,books))<5:continue
        depth=True
        net=[ceiling(b[3]) for b in books]
        if min(net)<12:continue
        minimum=True
        if len(pages)==1:return report('open')
        for g,face in costs.items():
            ub=margin(net,g,face)
            if ub>=-1:return report('open')
            best=ub if best is None else max(ub,best)
    if not depth:return report('depth')
    if not minimum:return report('floor')
    return report('stage',upper_micro_usd=ceil(best*1000000))

def preview(s,page):
    v.check(s.state=='armed' and s.follow and s.extended and hasattr(s,'pool'))
    seen=s.preview_pages
    v.check(len(seen)<3 and page['goods']==exposure.G[len(seen)])
    a,b,d=page['stamp']
    v.check(all(v.number(x) for x in (a,b,d)) and s.release<=a<=b<=min(s.deadline,s.now()+300))
    v.check(not seen or a>seen[-1]['stamp'][1])
    v.check(0<=page['stats']['rows']<=100 and 'diagnostic' in page)
    v.diagnostics(page)
    seen.append(page)
    out=bound(seen,s.pool[0])
    import qtycheck
    s.quantity_preview=qtycheck.audit(s,seen,seconds=.12)
    if out['reason']=='open' and qtycheck.blocks(s.quantity_preview):
        out['reason']='zero_supply'
    s.gate['before_pages']['prefix_bound']=out
    if out['reason'] in ('open','unknown'):return dict(ok=True,skip=False)
    s.state='skipped'
    s.record('skip',dict(material_end=s.pin.end,gate=s.gate,stop_reason='prefix_bound',
             exit_pages=len(seen),paired_windows=0,fee_scenario_only=True))
    return dict(ok=True,skip=True)
