"""Post-rejection BUFF B1 diagnostics. No prices, order keys or candidate leave this module."""
from collections import Counter
from itertools import pairwise
from time import perf_counter
import bands, exposure, ten

SHAPES=('valid','missing','null','blank','type','invalid')
LANES=('known','identity_ceiling','remaining_ceiling','terms_ceiling','known_terms')

def shapes(rows):
    c=Counter(r['uid_shape'] for r in rows)
    if set(c)-set(SHAPES):raise ValueError('shape')
    return {k:c[k] for k in SHAPES}

def parse(page,base,mapping,edges):
    rows=page['diagnostic']['rows']
    kept=[]
    owners={}
    reasons=Counter()
    for r,m in zip(rows,page['paired'],strict=True):
        if r['oid'] and owners.setdefault(r['oid'],r['user'])!=r['user']:
            raise ValueError('inconsistent attribution')
        if (type(m['pay']) is not bool or type(m['cool']) is not bool or
                m['fee'] not in ('nominal','other','unknown','zero')):
            raise ValueError('terms')
        kind=r['cond'][0]
        span=bands.intersection(r['cond'],mapping[page['goods']],base)
        if kind!='none':reasons['conditioned']+=1
        if not span:reasons['no_valid_band']+=1
        n,real,fr=(r[k][1] for k in ('num','real','frozen'))
        if fr:reasons['frozen']+=1
        if not n or real is None or real>n or fr is None:reasons['quantity_problem']+=1
        if not r['time_ok']:reasons['no_explicit_time']+=1
        if m['fee']!='nominal':reasons['fee_not_nominal']+=1
        if not m['pay']:reasons['pay_field_problem']+=1
        if not m['cool']:reasons['cool_field_problem']+=1
        if not r['active']:reasons['inactive']+=1
        if not r['oid']:reasons['no_order_key']+=1
        # The sole relaxation needed to measure missing user IDs. Never give
        # the row a synthetic account or feed it back into a ranked book.
        if not span or not bands.exposure(r,require_user=False):continue
        edges.update(span)
        positive=n-real-fr>0
        linked=r['link']==('linked' if r['user'] else 'no_uid')
        terms=(positive and linked and r['time_ok'] and m['pay'] and m['cool']
               and m['fee']=='nominal')
        if r['user'] and r['link']!='linked':reasons['filtered_unlinked']+=1
        kept.append((span,r,positive,terms))
    known=[r['user'] for _,r,_,_ in kept if r['user']]
    return kept,dict(goods=page['goods'],raw=shapes(rows),
        filtered=shapes(r for _,r,_,_ in kept),flags_overlap=dict(reasons),
        repeated_named_rows=len(known)-len(set(known)),
        filtered_zero_residual=sum(not pos for _,_,pos,_ in kept))

def counts(group,x):
    active=[(r,pos,terms) for (lo,hi),r,pos,terms in group if lo<=x<hi]
    def upper(rows):
        # At most one slot per order. An already attributed order cannot
        # contribute an extra slot just because another copy has a blank ID.
        by_id={r['user'] for r in rows if r['user']}
        return len(by_id)+len({r['oid'] for r in rows if not r['user']})
    return (len({r['user'] for r,_,_ in active if r['user']}),
            upper([r for r,_,_ in active]),upper([r for r,pos,_ in active if pos]),
            upper([r for r,_,ok in active if ok]),
            len({r['user'] for r,_,ok in active if ok and r['user']}))

def deficit(depth):
    return sum(max(0,5-n) for n in depth)

def measure(pages,lots,seconds=.35):
    deadline=perf_counter()+seconds
    if not 1<=len(pages)<=4 or [p['goods'] for p in pages]!=exposure.G[:len(pages)]:
        raise ValueError('page order')
    base=bands.bounds(exposure.PR)
    mapping=bands.mapping(exposure.PR)
    edges=set(base)
    groups,trace=zip(*(parse(p,base,mapping,edges) for p in pages))
    out=dict(scope='B1_read_pages_only',pages=list(trace),unread=4-len(pages),
             selection=False,added_windows=0,confirmed_buyers=0,net_ev=None)
    try:
        f=ten.Finder(lots)
        cells=[]
        for a,b in pairwise(sorted(edges)):
            if perf_counter()>deadline:raise ten.Incomplete()
            depths=list(zip(*(counts(group,a) for group in groups)))
            fit=any(f.minimum(g,a,b,deadline,require_new=True,witness=True) is not None
                    for g in range(1,10))
            cells.append((depths,fit))
        if perf_counter()>deadline:raise ten.Incomplete()
    except ten.Incomplete:
        return dict(out,status='unknown_timeout')
    if not any(fit for _,fit in cells):return dict(out,status='no_material_witness')
    metrics={}
    for i,name in enumerate(LANES):
        individual=[max(d[i][j] for d,_ in cells) for j in range(len(pages))]
        common=min(deficit(d[i]) for d,_ in cells)
        actual=min(deficit(d[i]) for d,fit in cells if fit)
        forced=[max(0,5-max(d[i][j] for d,fit in cells if fit)) for j in range(len(pages))]
        metrics[name]=dict(unavoidable_by_page=forced,joint_extra=actual-sum(forced),
                           separate_gap=deficit(individual),shared_gap=common,
                           pool_gap=actual,wear_conflict=common-deficit(individual),
                           material_penalty=actual-common)
    return dict(out,status='bounded',gaps=metrics)

def attach(s,data):
    if not hasattr(s,'pool') or getattr(s,'locked',None):return
    reason=data.get('stop_reason')
    if reason=='prefix_bound' and data['gate']['before_pages']['prefix_bound']['reason']=='depth':
        pages=s.preview_pages
    elif reason in ('no_common_five','no_ten'):
        pages=s.left['pages']
    else:return
    try:
        from paired import offset
        stamps=[p['stamp'] for p in pages]
        lo,hi=offset(stamps)
        clock=dict(request_response_ms=[[a-s.release,b-s.release] for a,b,_ in stamps],
                   common_offset_ms=[lo,hi] if lo<=hi else None)
        if lo>hi or any(not s.release<=a<=b<=s.deadline for a,b,_ in stamps):
            data['depth_loss']=dict(status='unknown_clock',clock=clock)
            return
        data['depth_loss']=dict(measure(pages,s.pool[0]),clock=clock)
    except (KeyError,ValueError,TypeError,IndexError,OverflowError):
        data['depth_loss']=dict(status='unknown_fields')

def present(data):
    z=data.get('depth_loss')
    if not z:return ''
    if z['status']!='bounded':return ' 已读页深度缺口未核定。'
    a,b,c,d,e=(z['gaps'][k]['pool_gap'] for k in LANES)
    msg=(f'即使补齐标识也至少缺 {b} 席。' if b else '补齐标识有可能填平表面缺口。')
    if not a:msg='可见账号数已够，仍需核对订单。'
    return (f" 已读 {len(z['pages'])} 页，按放行时十件可达磨损，可识别账号缺 {a} 席。"+msg+
            f"再查正余量至少缺 {c} 席，加查期限和费用等字段至少缺 {d} 席，"
            f"仅计标识齐全的合格行则缺 {e} 席。只算已读页，零缺口不证明成交。")
