"""B1-only creation-time capacity. Never changes a decision, places an order or
offers an alternative ten. Exact time bounds are conditional on one clock and
the reported timestamp precision. A positive bound does not establish expiry.
"""
from collections import Counter
from itertools import pairwise
import time
import accountcheck, bands, exposure, identity, paired, ready, ten, windowproof


def limit(span, stamp, bounds, delta=None):
    """Last permissible local material completion, inclusive (integer ms).
    delta=None requires the full creation interval before even the earliest
    generation time. For a fixed delta, allow the most favorable generation
    and creation instants. The latter branch is exclusion only.
    """
    l,h=span
    a,b,d=stamp
    low,high=bounds
    if low>high or l>h:return None
    if delta is None:
        return l-high-1 if h<=max(d,a+low) else None
    if not low<=delta<=high:return None
    latest=min(h,b+delta,d+999)
    return latest-delta-1 if l<=latest else None


def ladder(pages,stamps,bounds,delta,cut):
    """Aggregate only whole rows. Do not splice one order's birth onto another."""
    deadlines=[];books=[];depth=[]
    for page,stamp in zip(pages,stamps,strict=True):
        end={};price={}
        for group,span,fen in page:
            t=limit(span,stamp,bounds,delta)
            if t is None:continue
            end[group]=max(end.get(group,t),t)
            if t>=cut:price[group]=max(price.get(group,0),fen)
        if len(end)>=5:deadlines.append(sorted(end.values(),reverse=True)[4])
        books.append(sorted(price.values(),reverse=True))
        depth.append(len(price))
    return (min(deadlines) if len(deadlines)==4 else None),depth,books


def offsets(pages,stamps,bounds):
    # For one row, feasibility begins at l-b. Thereafter the latest possible
    # local birth is nonincreasing. Between starts neither the fifth order
    # statistic nor capped seat count can improve, even under shop merging.
    lo,hi=bounds
    return sorted({lo}|{l-s[1] for p,s in zip(pages,stamps,strict=True)
                        for _,(l,h),_ in p if lo<l-s[1]<=hi})


def evaluate(pages,stamps,bounds,cut):
    robust,depth,books=ladder(pages,stamps,bounds,None,cut)
    best=None;maximum=-1;witness=None;separate=[0]*4
    for shift in offsets(pages,stamps,bounds):
        end,v,_=ladder(pages,stamps,bounds,shift,cut)
        separate=[max(x,y) for x,y in zip(separate,v)]
        seats=sum(min(n,5) for n in v)
        if seats>maximum:maximum,witness=seats,v
        if end is not None and (best is None or end>best):best=end
    return dict(robust_depth=depth,robust_seats=sum(min(n,5) for n in depth),
                possible_seats=maximum,one_offset_depth=witness,
                separate_max_not_additive=separate,
                robust_margin_ms=None if robust is None else robust-cut,
                possible_margin_ms=None if best is None else best-cut),books


def collect(rnd):
    links=identity.Links([rnd])
    bad=accountcheck.collisions([rnd],links,paired.conflicts(rnd))
    maps=bands.mapping(exposure.PR);domain=bands.bounds(exposure.PR)
    edges=set(domain);pages=[];audit=[]
    for j,p in enumerate(rnd['pages']):
        rows=[];c=Counter()
        for r,m in paired.by_order(p):
            c['rows']+=1
            c['id_'+r['uid_shape']]+=1
            if r['cond'][0]!='none':c['conditioned']+=1
            if not (paired.eligible(r,m,bad) and m.get('supply_match') and
                    m.get('shop') and r['link']=='linked'):continue
            c['linked_visible']+=1
            mask=windowproof.missing(r,m)
            if mask&1:c['quantity_gap']+=1
            if m['fee']!='nominal':c['fee_gap']+=1
            if mask and not (mask==2 and r['expiry']==['null','unknown','unknown']):continue
            wear=bands.intersection(r['cond'],maps[p['goods']],domain)
            if not wear:continue
            c['filtered']+=1
            if mask==2:c['null_expiry']+=1
            info=rnd['_birth'][j].get(r['oid'])
            if not info or info[2:]!=(r['order_type'],m['tag']):
                c['ambiguous']+=1;continue
            if info[0] is None or info[1] in ('before_creation','after_date'):
                c['unusable_or_clipped']+=1;continue
            c['creation_'+r['created'][1]]+=1
            edges.update(wear)
            rows.append((wear,links.group[r['user']],info[0],r['fen'],mask==0))
        c['dated_groups_before_common_wear']=len({x[1] for x in rows})
        audit.append(dict(c));pages.append(rows)
    return pages,sorted(edges),audit


def fits(lots,limit_ms,lo,hi,deadline):
    # Only when there is NO original decision. A boolean existence test on
    # the actual frozen pool, never returned to the selector.
    pool=[t for t in lots if max(t.quote_since,t.since)<=limit_ms]
    if len({t.bucket for t in pool})<10:return False
    if time.perf_counter()>deadline:raise ten.Incomplete()
    finder=ten.Finder(pool)
    return any(finder.minimum(g,lo,hi,deadline,require_new=True,witness=True)
               for g in range(1,10))


def measure(s):
    r=s.left
    out=dict(scope='B1',used_for_selection=False,added_samples=0,
             execution_verified=False,verified_buyers=0,real_ev_usd=None,
             expiry_inferred=False,material_survival_proven=False)
    if (not r.get('supply_mode') or r['audit']['order_clock']['status']!='bounded'
        or r['audit'].get('supply_pages')!=[True]*4):
        return dict(out,status='unsupported')
    stamps=r['stamps'];bounds=paired.offset(stamps)
    if stamps[0][0]<s.release or r['stop']>s.deadline or bounds[0]>bounds[1]:
        return dict(out,status='out_of_window')
    lots=s.pool[0];locked=getattr(s,'locked',None)
    cut=r['material_end']
    checked=s.gate.get('before_pages',{}).get('at_first',{})
    retained=checked.get('not_invalidated')
    out['originals_not_invalidated_at_B1']=retained
    if locked:
        if len(locked)!=10 or not all(x in lots for x in locked):return dict(out,status='invalid_lock')
        cut=max(cut,*(max(t.quote_since,t.since) for t in locked))
        x=sum(t.wear for t in locked)/10
    rows,edges,audit=collect(r)
    out.update(page_filters=audit,locked_ten=bool(locked),clock_width_ms=bounds[1]-bounds[0],
               reference='original_quotes' if locked else 'snapshot_end_upper_only',
               first_request_lag_ms=stamps[0][0]-cut)
    deadline=time.perf_counter()+.4
    # A positive bound at the scan end is not enough: require every chosen
    # material and its price to have appeared by that band's fifth-buyer cutoff.
    best=None;possible=False;robust=False;cells=0
    try:
        for a,b in pairwise(edges):
            if locked and not a<=x<b:continue
            if time.perf_counter()>deadline:raise ten.Incomplete()
            cells+=1
            pages=[[(g,t,f) for (u,v),g,t,f,e in page if u<=a<v] for page in rows]
            z,books=evaluate(pages,stamps,bounds,cut)
            score=z['possible_seats'],z['robust_seats']
            if best is None or score>best[0]:best=score,z
            for lane in ['robust','possible']:
                margin=z[lane+'_margin_ms']
                if margin is None or margin<0 or (possible if lane=='possible' else robust):continue
                if not locked and not fits(lots,cut+margin,a,b,deadline):continue
                possible=True
                if lane=='robust':robust=True
            if locked:
                explicit=[[(g,t,f) for (u,v),g,t,f,e in page if e and u<=x<v] for page in rows]
                _,z['explicit_robust_depth'],_=ladder(explicit,stamps,bounds,None,cut)
                rated=ten.rate([[({'fen':p,'user':j},None) for j,p in enumerate(book)]
                                for book in books],sum(t.family==0 for t in locked),
                               sum(t.cost for t in locked))
                out['conditional_pressure_only']=rated[0] if rated and retained==10 else None
    except ten.Incomplete:
        return dict(out,status='incomplete')
    if not best:return dict(out,status='no_wear_band')
    return dict(out,status='bounded',cells=cells,best_single_band=best[1],
                five_each_with_materials=('robust_time' if robust else
                    'clock_dependent' if possible else 'excluded_for_dated_rows'))


class Observed(ready.Gated):
    def first_report(self):
        if hasattr(self,'pool') and hasattr(self,'left'):
            return measure(self)

def present(report):
    z=report.get('first_birth')
    if not z:return ''
    if z['status']!='bounded':return '首遍新单时间证据不足，保留未知。'
    if not z['locked_ten']:
        return ('首遍未锁十件，仅按可见材料做存在性检查。'+
            ('已知时间的新单无法配齐。' if z['five_each_with_materials']=='excluded_for_dated_rows'
             else '仍需十件锁价核对。'))
    held=z['originals_not_invalidated_at_B1']
    if held is not None and held<10:
        return '原十件在首遍结束前已有失效，未按新单估价。'
    b=z['best_single_band']
    return ('首遍按原十件锁价，四品时间证据充分的组数为 '+
            '、'.join(map(str,b['robust_depth']))+'。共用最有利时差至多 '+
            str(b['possible_seats'])+'/20 席。有效期限和交付仍需核实。')
