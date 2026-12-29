"""Can a single-title read explain the fifth missing account on a retained cut?
Diagnostic only. No account from a different response enters the outer book.
"""
from dataclasses import replace
from itertools import pairwise
import time

import cue, join, ten, waxscope


def snapshot(rows):
    out={}
    for r in rows:
        if r['name'] not in join.SPECS:continue
        out[r['id']]=(r['name'],r['wear'],r.get('paint'),r.get('seed'),r['mills'],r['delivery'])
    return out


def preflight(a,b,trace,i):
    """Current accepted A/B endpoints only. A request gate, never a lock."""
    if not a or not b or b.keys()-a.keys():return False
    pool=[]
    for k,(name,w,paint,seed,cost,delivery) in b.items():
        if a[k][:4]!=(name,w,paint,seed):continue
        shape=join.shape([1,k,cost,w,paint,seed,delivery],{1:name})
        if not shape:continue
        g,x,skin,bits=shape
        cut=cost<a[k][4]
        pool.append(ten.Lot(k,g,cost,x,not cut,(skin,bits),1,paint,0,0,'cut' if cut else 'B',seed))
    if len(pool)<10 or not any(not r.stable for r in pool):return False
    books=[waxscope.parse(j,waxscope.pack(j,[trace])[0]) for j in range(4)]
    try:
        return choose(pool,books,i,.16) is not None
    except ten.Incomplete:
        return False


def choose(pool,books,i,seconds,*,require_cut=True):
    """Optimistic fourth row bound for spending a single diagnostic slot.
    Non-UUID rows are prices only. No cross-product account counts.
    """
    import waxscan as s
    deadline=time.perf_counter()+seconds
    # Dynamic intervals are used only when the unfiltered counts look full.
    bands=i if isinstance(i,dict) else None
    if bands is None:weak=i if isinstance(i,frozenset) else {i}
    search=ten.Finder(pool)
    ends=sorted({z for b in books for v in b.values() for z in v[-1]})
    best=picked=None
    for lo,hi in pairwise(ends):
        if bands is not None:
            weak=bands.get((lo,hi))
            if not weak:continue
        fourth=[]
        for j,book in enumerate(books):
            named={};unknown=[]
            for u,tag,p,*rest in book.values():
                if not rest[-1][0]<=lo<rest[-1][1]:continue
                if u:named[u]=max(named.get(u,0),p)
                elif j in weak and tag in waxscope.DEFECT:unknown.append(p)
            if j in weak and len(named)>=5:break
            prices=sorted([*named.values(),*unknown],reverse=True)
            if len(prices)<5:break
            fourth.append(s.cash(prices[3],6))
        if len(fourth)<4:continue
        for g in range(1,10):
            if time.perf_counter()>deadline:raise ten.Incomplete()
            lots=search.minimum(g,lo,hi,deadline,require_new=True,require_cut=require_cut)
            if not lots:continue
            spend=s.purchase_cost(sum(r.cost for r in lots))
            upper=sum(w*y for w,y in zip((g,g,10-g,10-g),fourth))/20-spend
            if upper>=-1 and (best is None or upper>best):
                best,picked=upper,lots
    if time.perf_counter()>deadline:raise ten.Incomplete()
    return picked


def retained(db,pin,pool):
    frames,_=cue.material_hash(db,pin.seq)
    old=join.read_frame('asks',*frames[0][5:7])
    names=dict(db.execute('select n,name from instrument'))
    by_key={r.key:r for r in pool if r.stable}
    roles=[]
    for k,r in by_key.items():
        if k not in old or join.shape(old[k],names)!=(r.family,r.wear,*r.bucket):continue
        roles.append(replace(r,stable=False,source='cut') if old[k][2]>r.cost else r)
    return roles,by_key,old


def live_select(db,pin,pool,rows,report):
    """Only a full named primary response can lock. No later data at selection."""
    import waxscan as s
    roles,original,prior=retained(db,pin,pool)
    if len(roles)<10 or not any(r.source=='cut' for r in roles):return None
    chosen=s.choose(roles,rows,time.perf_counter()+.8,require_cut=True)
    if not chosen:return None
    g=sum(r.family==0 for r in chosen)
    face=sum(r.cost for r in chosen)
    diff=sum(max(0,prior[r.key][2]-r.cost) for r in chosen)
    books=s.ladder(rows,sum(r.wear for r in chosen)/10)
    model=s.calc(books,g,face)
    if not model['stage']:return None
    report['cut_lock']=dict(cuts=sum(r.source=='cut' for r in chosen),
        held=sum(r.stable for r in chosen),saving_mills=diff,B=model,
        restore_only_cut=s.calc(books,g,face+diff),spans_ms=[])
    return tuple(original[r.key] for r in chosen)


def witness(db,pin,pool,primary,weak,i):
    """Recompute on journal with tape invalidations, before inspecting later books."""
    import waxscan as s
    roles,by_key,old=retained(db,pin,pool)
    books=[{} for _ in range(4)]
    books[i]=weak
    for j,k,u,p,interval,plain in s.prepare(primary['rows']):
        if j!=i:books[j][k]=(u,'uuid',p,interval)
    picked=choose(roles,books,i,.5)
    if not picked:raise s.Skip('cut_not_supported')
    originals=tuple(by_key[r.key] for r in picked)
    meta=dict(held=sum(r.stable for r in picked),cuts=sum(not r.stable for r in picked),
              saving_mills=sum(max(0,old[r.key][2]-r.cost) for r in picked),
              gallery=sum(r.family==0 for r in picked),formal_lock=False,
              evidence='same_order_query_contrast_only')
    return originals,roles,picked,meta


def paired(pair,books,i,x,meta,face):
    """Only rows present with identical terms in ALL four views of the weak
    title. Both inner views must themselves show the same UUID. A response
    ordinal is meaningful only within this one probe. Never union accounts."""
    import waxscan as s
    left,right=pair
    known=s.ladder(s.prepare(s.match(left['rows'],right['rows'])),x)
    out=dict(outer_same_order=list(map(len,known)),same_order_inner_accounts=0,
             combined_response_confirmed=False,added_buyers=0)
    groups=[{k:v for k,v in b.items() if v[-1][0]<=x<v[-1][1]} for b in books]
    active={}
    for k,a in groups[0].items():
        if not all(k in b for b in groups[1:]):continue
        b,c,d=[m[k] for m in groups[1:]]
        if len({r[0] for r in (a,b,c,d) if r[0]})>1:raise s.Skip('binding_conflict')
        if not b[0] or b!=c or a!=d or a[2:]!=b[2:]:continue
        if not a[0] and a[1] not in waxscope.DEFECT:continue
        active[b[0]]=max(active.get(b[0],(0,0)),(a[2],k))
    out['same_order_inner_accounts']=len(active)
    if len(active)<5 or len(known[i])>=5 or any(len(v)<5 for j,v in enumerate(known) if j!=i):
        return out
    # Two scopes remain diagnostic even on a positive stress result.
    diagnostic=list(known)
    diagnostic[i]=sorted(((p,u,k) for u,(p,k) in active.items()),reverse=True)
    out['conditional']=s.calc(diagnostic,meta['gallery'],face)
    out['restore_only_cut']=s.calc(diagnostic,meta['gallery'],face+meta['saving_mills'])
    return out
