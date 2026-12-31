"""Four-way Waxpeer wear intersection. Only aggregate bands leave the feed."""
from bisect import bisect_right
from fractions import Fraction as F
from itertools import pairwise,combinations
import hashlib
import exposure,ten
import verify as v
from verify import check

RULE='first_book_net_6'
BASE=exposure.b.bounds(exposure.PR)
TRANS=tuple(exposure.b.mapping(exposure.PR).values())


def page(accepted,salt):
    """Input already excludes self, non-UUID, exhausted and schema-unknown rows."""
    rows={}
    counters={k:[0]*4 for k in ('wear','other','disjoint')}
    def token(v):
        return hashlib.blake2b(v.encode(),key=salt,digest_size=16).digest()
    for i,r in accepted:
        order=token('order/'+str(r['id']))
        check(order not in rows)
        user=token('user/'+r['by'].lower())
        flt=r['filters']
        span=BASE
        if flt is not None:
            if type(flt) is not dict or not flt or set(flt)-{'float_min','float_max'}:
                counters['other'][i]+=1
                continue
            try:
                span=exposure.b.intersection(['wear',[flt.get('float_min',0),flt.get('float_max',1)]],
                                             TRANS[i],BASE)
            except (ValueError,OverflowError):
                counters['other'][i]+=1
                continue
            if not span:
                counters['disjoint'][i]+=1
                continue
            counters['wear'][i]+=1
        rows[order]=(i,user,span,r['price'],r['amount']-r['filled'],r['allow_trade_locked'],
                     (r['amount'],r['filled'],tuple(sorted((flt or {}).items()))))
    return rows,counters


def sweep(current,previous,*,ranges=()):
    import focusrange
    # Keep both sets of endpoints so repeated buyers are tested at the same x.
    if any(current[k][:2]!=previous[k][:2] for k in current.keys()&previous.keys()):
        return dict(conflict=True)
    ends=sorted({*BASE,*(x for p in (current,previous) for r in p.values() for x in r[2])})
    best=within=None
    bands=[]
    for a,b in pairwise(ends):
        bids=[{} for _ in TRANS]
        prior=[set() for _ in TRANS]
        same=[set() for _ in TRANS]
        for i,u,(lo,hi),*_ in previous.values():
            if lo<=a<hi:prior[i].add(u)
        for key,(i,u,(lo,hi),p,q,lock,terms) in current.items():
            if not lo<=a<hi:continue
            bids[i][u]=max((p,q),bids[i].get(u,(0,0)))
            old=previous.get(key)
            if old and old[2:]==((lo,hi),p,q,lock,terms):same[i].add(u)
        depth=list(map(len,bids))
        rank=sum(max(0,5-d) for d in depth),-min(depth),a
        if best is None or rank<best[0]:best=rank,depth
        if ranges and (within is None or rank<within[0]) and focusrange.intersects(ranges,a,b):
            within=rank,depth
        if min(depth)<5:continue
        top=[sorted(d.values(),reverse=True)[:5] for d in bids]
        bands.append(dict(lo=str(a),hi=str(b),depth=depth,
            repeat=[len(prior[i]&d.keys()) for i,d in enumerate(bids)],
            same_terms=list(map(len,same)),
            prices=[[p for p,q in group] for group in top],
            min_remaining=min(q for group in top for p,q in group)))
    out=dict(closest=best[1],bands=bands)
    if bands and within and min(within[1])<5:
        out['material_gap']=dict(closest=within[1],ranges=focusrange.encode(ranges))
    return out


def evaluate(info,chosen,pool,previous_ok):
    """Eight are already fixed. Test exact B snapshot complements, never tape guesses."""
    if info.get('conflict'):return dict(status='order_conflict')
    out=dict(closest=info['closest'],evidence=info['counts'],ten_locked=False,
             net_ev_usd=None,verified_buyers=0)
    # A three-head read (300) can follow a two-head read (200).
    check(len(info["bands"])<=1001)
    candidates=[]
    total=sum(r.wear for r in chosen)
    lower=total/10
    if 'first_curve' in info:
        import focusfloor
        lower=focusfloor.minimum(chosen)
        out['min_mean']=str(lower)
    for d in info['bands']:
        a,b=F(d['lo']),F(d['hi'])
        check(BASE[0]<=a<b<=BASE[1] and len(d['depth'])==4 and min(d['depth'])>=5)
        if lower<b and total+2>=10*a:candidates.append((a,b,d))
    if not candidates:return dict(out,status='no_shared_support')
    starts=[a for a,b,d in candidates]
    used={r.bucket for r in chosen}
    spare=[r for r in pool if r.bucket not in used]
    check(len(spare)<=150)
    use_net='selection_rule' in info
    if use_net:check(info['selection_rule']==RULE)
    fixed=sum(t.cost for t in chosen)
    best=None
    frontier={}
    eligible=0
    for r,s in combinations(spare,2):
        if r.bucket==s.bucket or r.base and s.base:continue
        gallery=sum(t.family==0 for t in (*chosen,r,s))
        if not 1<=gallery<=9:continue
        x=(total+r.wear+s.wear)/10
        i=bisect_right(starts,x)-1
        if i<0 or x>=candidates[i][1]:continue
        rank=(r.cost+s.cost,sorted((r.key,s.key)))
        option=(rank,x,candidates[i][2],gallery,r,s)
        if best is None or rank<best[0]:best=option
        if use_net:
            eligible+=1
            # Within one first-book band and family count, revenue and
            # concentration are constant. Purchase cost increases strictly,
            # including below the minimum funding amount.
            key=i,gallery
            if key not in frontier or rank<frontier[key][0]:frontier[key]=option
    if best is None:return dict(out,status='outer_only')
    if use_net:
        cheapest=best
        def decision(option):
            rank,_,book,g,_,_=option
            return policy(book['prices'],g,fixed+rank[0]),rank
        best=min(frontier.values(),key=decision)
        out['selection']=dict(rule=RULE,compatible_pairs=eligible,
                              scored_groups=len(frontier),changed=best[0]!=cheapest[0],
                              cheapest_two_mills=cheapest[0][0],cheapest_gallery=cheapest[3])
    _,x,band,gallery,r,s=best
    out.update(status='pair_selected',normalized_mean=str(x),gallery=gallery,
               base_count=8+int(r.base)+int(s.base),depth=band['depth'],
               two_mills=r.cost+s.cost,face_mills=sum(t.cost for t in (*chosen,r,s)))
    if previous_ok:
        out.update(repeated_accounts=band['repeat'],same_order_terms=band['same_terms'])
    return out,(r,s),band


def purchase_cost(cost):
    paid=F(cost,1000)
    spend=(paid*F('1.039')+F('.35'))*v.CARRY
    if paid<5:spend+=(5-paid)*(F('1.039')*v.CARRY-F('.985')*F('.99'))
    return spend

def cash(p,sale):
    return F('.99')*(F(p,1000)*F(100-sale,100)*F('.985')*F('.99')-F('.99'))

def exact(prices,g,cost,sale):
    """3.27 pressure assumptions. Each list is already grouped by buyer."""
    check(1<=g<=9 and len(prices)==4 and sale in (2,6))
    check(all(len(b)==5 and b==sorted(b,reverse=True) and
              all(type(p) is int and 0<p<10**9 for p in b) for b in prices))
    weights=[F(g,20)]*2+[F(10-g,20)]*2
    net=[[cash(p,sale) for p in b[2:5]] for b in prices]
    revenue=[sum(w*y[i] for w,y in zip(weights,net)) for i in range(3)]
    spend=purchase_cost(cost)
    base=[y-spend for y in revenue]
    stress=[y-F('1.01')*spend for y in revenue]
    ok=(min(y[1] for y in net)>=12 and all(w*y[0]<=F('.45')*(revenue[1]+w*(y[0]-y[1]))
                                         for w,y in zip(weights,net)))
    price_line=lambda a:a[0]>=1 and a[1]>0 and a[2]>=0
    line=lambda a:ok and price_line(a)
    return base,stress,ok,line(base),line(stress)


def policy(prices,g,cost):
    # No later quote, availability or fill count enters this ordering.
    base,stress,ok,line,stressed=exact(prices,g,cost,6)
    stage=ok and base[1]>=-1
    return (not stressed,not line,not stage,not ok,-base[1],-base[2],-base[0])


def pressure(prices,g,cost,sale):
    base,stress,ok,line,stressed=exact(prices,g,cost,sale)
    out=lambda seq:[round(float(y),6) for y in seq]
    result=dict(sale_pct=sale,controls=ok,net234=out(base),stress234=out(stress),
                stage=ok and base[1]>=-1,line=line,stress_line=stressed)
    return result


def screen(db,pin,stop,report,route,chosen,lots,*,selected=None):
    info=route['wear4']
    repeat_ok='previous_start_ms' in report and info.get('prior')==[
        report.get('previous_start_ms'),report.get('previous_end_ms')]
    result=evaluate(info,chosen,lots,repeat_ok)
    if isinstance(result,dict):return result
    out,pair,band=result
    lost=ten.losses(db,pin,pin.end,stop,pair)
    if lost:return dict(out,status='supplement_lost',lost=len(lost))
    if selected is not None:selected.extend(pair)
    return dict(out,status='ten_screen',top5_mills=band['prices'],
                min_remaining=band['min_remaining'],
                pressure_only=[pressure(band['prices'],out['gallery'],out['face_mills'],sale)
                               for sale in (6,2)])
