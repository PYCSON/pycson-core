"""B1 display-vs-response comparison. No additional reads or price selection."""
from itertools import pairwise
from time import perf_counter
import bands, exposure, ten
from verify import alias,check

def inspect(page):
    # The installed panel already requires a unique timed resource, product,
    # price cell and matching button remaining count before emitting actions.
    proof=page.get('screen',{})
    kind=proof.get('kind')
    if kind!='keyed' or 'actions' not in proof:
        return dict(status=kind if kind in ('remain_conflict','buyer_conflict','time_unbound',
            'partial_keys','price_only','conflict') else 'unbound')
    rows=page['diagnostic']['rows']
    cells=proof['cells']
    buttons=proof['actions']
    check(0<len(rows)==len(cells)==len(buttons)<=100)
    index={}
    for oid,price,left in cells:
        check(alias(oid) and oid not in index and type(price)is int and 0<price<=999999999
              and type(left)is int and 0<=left<=1000000)
        index[oid]=(price,left)
    buyers={}
    for oid,user in buttons:
        check(alias(oid) and oid not in buyers and (user is None or alias(user)))
        buyers[oid]=user
    zeros=own=0
    for r,m in zip(rows,page['paired'],strict=True):
        key=r['oid']
        check(key in index and key in buyers and type(m['shown'])is int
              and index.pop(key)==(r['fen'],m['shown']))
        owner=buyers.pop(key)
        n,b,f=[r[k][1] for k in ('num','real','frozen')]
        check(all(type(v)is int and 0<=v<=1000000 for v in (n,b,f)) and n>0)
        check(n-b-f==m['shown'])
        if owner is None:
            own+=1
            continue
        check(alias(r['user']) and owner==m['profile'])
        if r['link']=='linked':check(owner==r['user'])
        zeros+=int(m['shown']==0)
    return dict(status='matched',supply=len(rows)-own,cancel=own,zero=zeros)

def counts(groups,x):
    # Keep the widest visible bound even if fees, profiles or payment fields
    # later fail. For attribution also compare rows with those fields held fixed.
    result=[]
    for group in groups:
        ids=[set() for _ in range(4)]
        for (lo,hi),u,pos,fields in group:
            if lo<=x<hi:
                ids[0].add(u)
                if pos:ids[1].add(u)
                if fields:
                    ids[2].add(u)
                    if pos:ids[3].add(u)
        result.append(tuple(map(len,ids)))
    return list(zip(*result))

def compare(pages,lots,deadline):
    from paired import offset
    stamps=[p['stamp'] for p in pages]
    a,b=offset(stamps)
    if a>b or any(y[0]<=x[1] for x,y in pairwise(stamps)):return dict(status='clock_unknown')
    check(1<=len(pages)<=4 and [p['goods'] for p in pages]==exposure.G[:len(pages)])
    trace=[]
    for page in pages:
        try:result=inspect(page)
        except (ValueError,TypeError,KeyError,IndexError,AttributeError):result=dict(status='inconsistent')
        trace.append(dict(goods=page['goods'],**result))
    out=dict(pages=trace,unread=4-len(pages),added_windows=0,execution_verified=False)
    if any(z['status']!='matched' for z in trace):return dict(out,status='unresolved')
    if not any(z['zero'] for z in trace):return dict(out,status='no_zero_supply',lost_fifth=0)
    # Cancel buttons are not buy-side evidence. Do not attribute their effect
    # to quantity, or use a partial page to shorten the pass.
    if any(z['cancel'] for z in trace):return dict(out,status='cancel_present')
    base=bands.bounds(exposure.PR)
    transform=bands.mapping(exposure.PR)
    edges=set(base)
    groups=[]
    for page in pages:
        group=[]
        for r,m in zip(page['diagnostic']['rows'],page['paired'],strict=True):
            if not bands.exposure(r):continue
            span=bands.intersection(r['cond'],transform[page['goods']],base)
            if not span:continue
            edges.update(span)
            fields=(r['link']=='linked' and r['time_ok'] and m['pay'] is True
                    and m['cool'] is True and m['fee']=='nominal')
            group.append((span,r['user'],m['shown']>0,fields))
        groups.append(group)
    f=ten.Finder(lots)
    fits=[]
    for l,h in pairwise(sorted(edges)):
        if perf_counter()>deadline:raise ten.Incomplete()
        if any(f.minimum(g,l,h,deadline,require_new=True,witness=True) is not None for g in range(1,10)):
            fits.append(counts(groups,l))
    if perf_counter()>deadline:raise ten.Incomplete()
    if not fits:return dict(out,status='no_ten_witness')
    for j,t in enumerate(trace):
        t['max_ids']=[max(v[i][j] for v in fits) for i in range(4)]
    def loss(i):
        return sum(t['max_ids'][i]>=5>t['max_ids'][i+1] for t in trace)
    # Independent page maxima can occur at different means.
    common=[any(min(v[i])>=5 for v in fits) for i in range(4)]
    return dict(out,status='bounded',common=common,lost_fifth=loss(0),lost_fifth_with_terms=loss(2))

def audit(s,pages,seconds=.2):
    try:
        if not all(s.release<=p['stamp'][0]<=p['stamp'][1]<=s.deadline for p in pages):
            return dict(status='clock_unknown')
        z=compare(pages,s.pool[0],perf_counter()+seconds)
        z['page_ms_from_release']=[[p['stamp'][i]-s.release for i in (0,1)] for p in pages]
        return z
    except ten.Incomplete:return dict(status='timeout')
    except (ValueError,TypeError,KeyError,IndexError,AttributeError,OverflowError):
        return dict(status='inconsistent')

def blocks(z):
    return z.get('status')=='bounded' and z['common'][:2]==[True,False]

def attach(s,data):
    if not getattr(s,'follow',False) or not hasattr(s,'pool'):return
    if data.get('stop_reason')=='prefix_bound':
        data['quantity_check']=s.quantity_preview
    elif hasattr(s,'left'):
        data['quantity_check']=audit(s,s.left['pages'])

def present(data):
    z=data.get('quantity_check',{})
    if z.get('status')=='bounded':
        return (f" 首读 {len(z['pages'])} 页，按放行时材料可达磨损，排除显示余量为零的订单后，"
                f"{z['lost_fifth']} 个产物失去第五个账号，固定条款筛选后为 {z['lost_fifth_with_terms']} 个。")
    if z.get('status')=='unresolved':return ' 显示余量未能全部逐单对上，未推断缺席。'
    return ''
