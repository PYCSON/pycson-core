"""First-read contingency test only. Never add a buyer, order, item or observation."""
from collections import Counter
import accountcheck,bands,exposure,identity,ten

LABELS=('B1','B2','C','D')

def screen(rnd):
    a=rnd['audit']
    return (rnd.get('supply_mode') and not a.get('source_changed') and
            a.get('supply_pages')==[True]*4 and a['order_clock']['status']=='bounded'
            and [p['goods'] for p in rnd['pages']]==exposure.G)

def admissible(item,bad,paired):
    r,m=item
    return (r['oid'] and r['link']=='linked' and m.get('shop') and
            m.get('supply_match') and m.get('display_supported') and
            paired.eligible(r,m,bad) and paired.aligned(r,m))

def pin(first,x,paired):
    # Follow the production tie order. Do not move a sixth group into an
    # unavailable seat, or count any second order of the withdrawn group.
    links=identity.Links([first])
    bad=paired.conflicts(first)
    bad|=accountcheck.collisions([first],links,bad)
    frozen=paired.freeze(first,accept=paired.aligned)
    books=links.reduce(next(b for a,h,b in frozen if a<=x<h))
    if min(map(len,books))<5:return None
    domain=bands.bounds(exposure.PR)
    transforms=bands.mapping(exposure.PR)
    pins=[]
    for p,book in zip(first['pages'],books,strict=True):
        if not all(admissible(t,bad,paired) for t in book[:5]):return None
        grouped={r['user']:[(r,m)] for r,m in book[1:5]}
        for r,m in paired.by_order(p):
            seat=grouped.get(r['user'])
            if not seat:continue
            top=seat[0]
            if r['fen']>=top[0]['fen'] or r['oid']==top[0]['oid']:continue
            if accountcheck.offer_key(r,m)!=accountcheck.offer_key(*top):continue
            if not admissible((r,m),bad,paired):continue
            band=bands.intersection(r['cond'],transforms[p['goods']],domain)
            if band and band[0]<=x<band[1]:seat.append((r,m))
        pins.append((book[0],list(grouped.values())))
    return pins

def audit(rounds,locked,paired):
    out=dict(cuts=[],used_for_selection=False,execution_verified=False,
             confirmed_buyers=0,additional_samples=0,net_realized_usd=None)
    if (len(locked)!=10 or len({t.bucket for t in locked})!=10 or
        sum(t.base for t in locked) not in (8,9) or not 2<=len(rounds)<=4
        or not screen(rounds[0])):return dict(out,status='unknown_material_or_screen')
    g=sum(t.family==0 for t in locked)
    cost=sum(t.cost for t in locked)
    pins=pin(rounds[0],sum(t.wear for t in locked)/10,paired)
    if not pins:return dict(out,status='no_direct_anchor')
    out['reserve_orders']=sum(len(seat)-1 for _,seats in pins for seat in seats)
    # Missing or changed orders never return. C and D cannot rescue earlier cuts.
    dead=set()
    for i,rnd in enumerate(rounds):
        prefix=rounds[:i+1]
        lo,hi=paired.offset([s for v in prefix for s in v['stamps']])
        if not screen(rnd) or lo>hi:return dict(out,status='unknown_screen_or_clock')
        links=identity.Links(prefix)
        bad=paired.conflicts(*prefix)
        bad|=accountcheck.collisions(prefix,links,bad)
        depth=[];primary=[];ladders=[];lower=0
        for j,(lead,seats) in enumerate(pins):
            lookup={r['oid']:(r,m) for r,m in paired.by_order(rnd['pages'][j])}
            owners=Counter(links.group[r['user']] for r,m in [lead]+[s[0] for s in seats])
            bids=[];direct=0
            for seat in seats:
                chosen=None
                for k,(r,m) in enumerate(seat):
                    key=(j,r['oid'])
                    if key in dead:continue
                    item=lookup.get(r['oid'])
                    if (owners[links.group[r['user']]]!=1 or not item or not admissible(item,bad,paired)
                        or paired.reason(r,m,item,bad) or r['order_type']!=item[0]['order_type']
                        or accountcheck.offer_key(r,m)!=accountcheck.offer_key(*item)):
                        dead.add(key)
                        continue
                    direct+=int(k==0)
                    if chosen is None or r['fen']>chosen:chosen=r['fen']
                if chosen is not None:bids.append(chosen)
            lower+=len(bids)-direct
            primary.append(direct);depth.append(len(bids))
            ladders.append(sorted(bids,reverse=True))
        mark=ten.after_removal(ladders,g,cost)[0] if min(depth)==4 else None
        out['cuts'].append(dict(through=LABELS[i],primary=primary,with_reserve=depth,
                                lower_seats=lower,pressure=mark))
    return dict(out,status='observed_prefix')

def attach(chain,rounds,locked,paired):
    z=audit(rounds,locked,paired)
    complete=(z['status']=='observed_prefix' and len(z['cuts'])==4 and
              chain.get('stop_reason')=='D_observed' and chain.get('exit_rechecks')==2)
    z['through_D']=complete
    if complete:
        for name,flag in [('stage','pressure_stage'),('line','pressure_line'),('stress','pressure_line_stress')]:
            z[name+'_all']=all(bool(c['pressure'] and c['pressure'][flag]) for c in z['cuts'])
        z['stage_needs_lower']=z['stage_all'] and any(c['lower_seats'] for c in z['cuts'])
    chain['standing_orders']=z

def present(data):
    z=data.get('follow',{}).get('standing_orders',{})
    if not z.get('through_D'):return ''
    if z['stage_needs_lower']:return ' 仅靠首读已在的同账号低单才保住撤首后阶段线，未确认成交。'
    if not z['stage_all']:return ' 固定首读四个后续账号及原单，未全程达到阶段线。'
    return ' 固定首读原单的阶段压力测试通过，未确认成交。'
