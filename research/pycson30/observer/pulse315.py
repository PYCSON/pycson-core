"""Observed offers only. Joint zero/one/two-outlier search over flexible collections."""
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import product, accumulate
from bisect import insort
import math
import engine315 as e

P=e.profile('fowl')
G=tuple(P.pop('allocation'))
for group,name,span,grades in (
    (0,'Five-SeveN | Fowl Play',1.,(1,3)),
    (1,'Dual Berettas | Melondrama',1.,(2,3)),
    (1,'MP7 | Abyssal Apparition',1.,(3,)),
    (1,'FAMAS | Rapid Eye Movement',1.,(2,3)),
    (2,'XM1014 | XOXO',.9,(3,)),
    (2,'MP9 | Food Chain',1.,(2,3)),
    (3,'P90 | Shallow Grave',.75,(1,4)),
    (3,'Sawed-Off | Wasteland Princess',.7,(2,))):
    for grade in grades:
        P['inputs'][e.ST+name+' ('+e.target.GRADES[grade]+')']=(G[group],0.,span)


def group_of(x):
    return P['inputs'][x.skin][0]


def prices(rows):
    if type(rows) is not list or len(rows)>4000:raise ValueError('size')
    return tuple(e.item(P,x) for x in rows)


def references(first):
    """First view only. Compare to 3rd unit of same title at no worse wear.
    Require five observations and cap the reference at 125% of the grade's
    third ask so that isolated sticker premiums cannot create huge signals.
    """
    by_title=defaultdict(list)
    for x in e.merge(first):
        by_title[x.skin].append(x)
    ref={}
    for seq in by_title.values():
        if len(seq)<5:continue
        limit=seq[2].price*125//100
        ordered=[]
        for x in sorted(seq,key=lambda x:x.raw):
            insort(ordered,x.price)
            if len(ordered)>=5:ref[x.key]=min(ordered[2],limit)
    return ref


def flags(items,ref):
    return {x.key for x in items if 100*x.price<=96*ref.get(x.key,0)}


def intersect(first,second):
    """For offline panels only: match at identical venue, name and binary32 wear.
    The online path also checks order/asset signatures before this step.
    """
    def site_pool(items):
        return {(x.site,x.key):x for site in ('W','Market')
                for x in e.merge(o for o in items if o.site==site)}
    a,b=site_pool(first),site_pool(second)
    return tuple(max((x,b[k]),key=lambda r:r.price) for k,x in a.items() if k in b)


def book_state(book,known):
    book=e.ladder(P,book)
    known=e.ladder(P,known)
    for n,v in known.items():
        if len(v)>len(book[n]) or any(x>y for x,y in zip(v,book[n])):
            raise ValueError('buyer subset')
    return book,known


def routes(book):
    """Prune on third-bid depth, liquidity and concentration before inventory work."""
    for a in range(11):
        for b in range(11-a):
            for c in range(11-a-b):
                mix=dict(zip(G,(a,b,c,10-a-b-c)))
                legs=e.weight(P,mix)
                if any(len(book[n])<3 or book[n][2]*.9506*.98<12 for n in legs):continue
                gross=e.gross(P,mix,book)
                peak=max(book[n][2]*v for n,v in legs.items())/gross[2]
                if peak>.45:continue
                lim=e.target.limits({'outputs':{n:P['outputs'][n] for n in legs}})
                yield mix,gross,peak,tuple(round(t*10*e.UNIT) for t in lim)


def optimistic(items,book,extra):
    """Optimistic bound on the present screen, ignoring wear, alert count and wallet residue."""
    costs={g:[x.price/1000 for x in e.merge(items) if group_of(x)==g] for g in G}
    def score(mix,gross):
        ask=sum(sum(costs[g][:k]) for g,k in mix.items())
        return gross[2]*e.SELL-(.99+extra+e.SITE+e.BUY*ask)
    return max((score(mix,gross) for mix,gross,_,_ in routes(book)
                if all(len(costs[g])>=k for g,k in mix.items())),default=None)


SLOPES=(0,100,250,500,1000,1700,2500,3500,5000,7000,10000,16000,25000,50000,-100,-500,-1500,-5000,-15000)


def projections(seq):
    # Exact integer support functions. Each feasible k-subset costs at
    # least sum(k lowest tilted prices) minus slope times an endpoint.
    return [list(accumulate(sorted(x.price*e.UNIT+s*x.norm for x in seq)[:9],initial=0))
            for s in SLOPES]


def cheapest(columns,lo,hi,work,suffix):
    """Minimize face sum for one exact alert count by bounded product traversal."""
    if any(not col for col in columns):return None

    rem=[(0,0,0)]
    for col in reversed(columns):
        cost,low,high=rem[-1]
        rem.append((cost+col[0][0],low+min(x[1] for x in col),high+max(x[1] for x in col)))
    best=None
    def step(i,p,w,z):
        nonlocal best
        j=len(columns)-i
        cost,low,high=rem[j]
        if (best and p+cost>=best[0]) or w+low>=hi or w+high<lo:return
        if best and any((p-best[0])*e.UNIT+q+s*(w-(hi if s>=0 else lo))>=0
                        for s,q in zip(SLOPES,suffix[i])):return
        if not j:
            best=(p,z)
            return
        for price,v,xs in columns[i]:
            work.take(1)
            if best and p+price+rem[j-1][0]>=best[0]:break
            step(i+1,p+price,w+v,z+xs)
    step(0,0,0,())
    return best


def paid_by(items):
    paid=Counter()
    for x in items:paid[x.site]+=x.price/1000
    return paid


def caps(picks,k,gross,extra):
    """Fixed basket budgets for the flagged units, same proportions and wear."""
    if not k:return None
    anchors=picks[:k]
    other=paid_by(picks[k:])
    target=gross[1]*e.SELL-1.
    def limit(i):
        if gross[i] is None:return None
        ceiling=min(target,gross[i]*e.SELL)
        v=e.split_limit(other,anchors,ceiling,extra)
        return None if v is None else max(0,math.floor((v-1.e-6)*1000)/1000)
    return dict(observed=sum(x.price for x in anchors)/1000,third=limit(2),fourth=limit(3))


def search(items,ref,book,known,extra=0.,limit=18000000):
    """Return separate winners by exact signal count. Never fill a missing fourth price."""
    e.amount(extra)
    book,known=book_state(book,known)
    watch=flags(items,ref)
    work=e.Work(limit)
    targets=list(routes(book))
    best={}
    lower={}
    wins_by_cap=[[-math.inf]*3 for _ in range(3)]
    screened=0
    for site in ('W','Market','both'):
        rows=e.merge(x for x in items if x.site==site or site=='both')
        if len(rows)<10 or (site=='both' and len(set(x.site for x in rows))==1):continue
        parts={(g,j):tuple(x for x in rows if group_of(x)==g and int(x.key in watch)==j)
               for g in G for j in (0,1)}
        projected={key:projections(seq) for key,seq in parts.items()}
        todo=[]
        @lru_cache(None)
        def layers(g,j,lo,hi):
            return e.pieces(parts[g,j],2 if j else 9,lo,hi,work)
        for mix,gross,peak,(lo,hi) in targets:
            choices=[range(max(0,n-len(parts[g,0])),min(2,n,len(parts[g,1]))+1)
                     for g,n in mix.items()]
            for counts in product(*choices):
                k=sum(counts)
                if k>2:continue
                idx=(tuple(mix.values()),k)
                jobs=[(g,j,count) for (g,n),f in zip(mix.items(),counts)
                      for j,count in ((1,f),(0,n-f)) if count]
                if any(n>9 for g,j,n in jobs):continue  # one collection violates 45%
                projections_by_job=[tuple(z[n] for z in projected[g,j]) for g,j,n in jobs]
                bound=max(sum(v)-t*(hi if t>=0 else lo) for v,t in zip(zip(*projections_by_job),SLOPES))
                lb=.99+extra+e.SITE*(2 if site=='both' else 1)+bound/e.UNIT/1000*e.BUY
                credits=(gross[2]*e.SELL,min(gross[1]*e.SELL-1,gross[2]*e.SELL),
                         min(gross[1]*e.SELL-1,gross[3]*e.SELL) if gross[3] is not None else -math.inf)
                todo.append((max(credits)-lb,idx,credits,lb,jobs,projections_by_job,mix,gross,peak,(lo,hi)))
        for _,idx,credits,lb,jobs,proj,mix,gross,peak,(lo,hi) in sorted(todo,key=lambda z:-z[0]):
            k=idx[1]
            # A cap-k incumbent works for every looser cap. Compare the three
            # objectives independently so that the fourth cannot be lost.
            if all(q==-math.inf or q-lb<wins_by_cap[k][i]-1.e-9 for i,q in enumerate(credits)):
                screened+=1
                continue
            pairs=sorted(((layers(g,j,lo,hi)[n],v) for (g,j,n),v in zip(jobs,proj)),
                         key=lambda t:len(t[0]))
            columns=[x for x,v in pairs]
            suffix=[(0,)*len(SLOPES)]
            for _,vals in reversed(pairs):
                suffix.append(tuple(x+y for x,y in zip(suffix[-1],vals)))
            v=cheapest(columns,lo,hi,work,suffix[::-1])
            if not v:continue
            price,selected=v
            paid=paid_by(selected)
            cost=e.expense(paid,extra)
            lb=(.99+extra+2*e.SITE+price/1000*e.BUY) if site=='both' else cost
            lower[idx]=min(lower.get(idx,math.inf),lb)
            if idx not in best or cost<best[idx][0]:
                best[idx]=cost,selected,mix,gross,peak,(lo,hi)
            for h in range(k,3):
                for i,q in enumerate(credits):
                    wins_by_cap[h][i]=max(wins_by_cap[h][i],q-cost)
        layers.cache_clear()
    results=[]
    for idx,(cost,xs,mix,gross,peak,(lo,hi)) in best.items():
        k=idx[1]
        picks=sorted(xs,key=lambda x:(x.key not in watch,x.skin,x.price,x.raw))
        w=sum(x.norm for x in picks)
        if (not lo<=w<hi or len(picks)!=10 or len(set(x.key for x in picks))!=10
                or sum(x.key in watch for x in picks)!=k or Counter(map(group_of,picks))!=Counter(mix)):
            raise ArithmeticError('invalid allocation')
        mean=w/e.UNIT/10
        for g,a,h,grade in P['outputs'].values():
            if not mix[g]:continue
            raw=a+mean*(h-a)
            if (not e.target.EDGES[grade]<=raw<e.target.EDGES[grade+1] or
                min(abs(raw-d) for d in e.target.EDGES[1:-1])<e.target.GUARD-1.e-10):
                raise ArithmeticError('grade')
        def nets(levels):return [None if q is None else q*e.SELL-cost for q in levels]
        net=nets(gross)
        identity=nets(e.gross(P,mix,known))
        def margin(i):return min(net[1]-1.,net[i]) if net[i] is not None else None
        results.append(dict(mix={g:m for g,m in mix.items() if m},hits=k,cost=cost,
                     gap=max(0.,cost-lower[idx]),mean=mean,peak=peak,net=net,known=identity,
                     third=margin(2),fourth=margin(3),caps=caps(picks,k,gross,extra),
                     rows=[x.export() for x in picks]))
    def wins(cap):
        opts=[x for x in results if x['hits']<=cap]
        def win(field):
            return max((x for x in opts if x[field] is not None),
                       key=lambda x:(x[field],x['net'][2],-x['hits']),default=None)
        return dict(raw=max(opts,key=lambda x:x['net'][2],default=None),
                    third=win('third'),fourth=win('fourth'))
    return dict(unique=len(e.merge(items)),signals=len(watch),routes=len(targets),
                witnesses=len(best),screened=screened,used=limit-work.left,tiers=[wins(k) for k in (0,1,2)],
                gap=max((x['gap'] for x in results),default=0.))


def verify(d,extra=None):
    from datetime import datetime
    import watch314 as watch
    if d['format']!='check315' or d['code'] not in ('fowl','pulse'):
        raise ValueError('requires complete B or capture')
    extra=e.amount(d['extra'] if extra is None else extra)
    start=datetime.fromisoformat(d['started'])
    elapsed=e.amount(d['elapsed'])
    clock=[start.timestamp()+e.amount(x) for x in d['pass_seconds']]
    market=d['market_calls']
    if (start.tzinfo is None or clock[0]!=start.timestamp() or
        clock[-1]-clock[0]>elapsed+2 or len(clock)!=2+2*(d['kind']=='double') or
        market not in (0,len(clock)//2)):
        raise ValueError('timing')
    old=d['code']=='fowl'
    if set(P['outputs'])!=set(d['book']) or any(
            not isinstance(v,list) or len(v)>5 for k in ('book','known') for v in d[k].values()):
        raise ValueError('incomplete book')
    book,known=book_state(d['book'],d['known'])
    items=prices(d['rows'])
    first=items if old else prices(d['first'])
    if not market and any(x.site!='W' for x in items+first):
        raise ValueError('site')
    if old and any(x.skin not in e.profile('fowl')['inputs'] for x in items):
        raise ValueError('scope')
    ref=references(first)
    hits=flags(first,ref)
    info=dict(legacy=old,initial=len(hits),first=len(e.merge(first)),extra=extra,
              covered=len({x.skin for x in first}))
    if d['kind']=='prefilter' and not old and d['reason'] in ('far','no_depth'):
        if items or d['known'] or not 0<=clock[-1]-clock[0]<=180:raise ValueError('screen')
        return dict(info,screen=True)
    if (d['kind']!='double' or d['reason']!='checked' or set(d['known'])!=set(P['outputs'])):
        raise ValueError('not verified')
    watch.aligned(clock,[])
    if not old:
        a=Counter((r.site,r.key) for r in first)
        if Counter((r.site,r.key) for r in items)-a:
            raise ValueError('unmatched')
        floors={(r.site,r.key):r.price for r in sorted(first,key=lambda r:-r.price)}
        if any(x.price<floors[x.site,x.key] for x in items):raise ValueError('optimistic')
    result=search(items,ref,book,known,extra)
    if not flags(items,ref)<=hits:raise ValueError('not in first observation')
    return dict(info,screen=False,**result)


def money(q):
    return '缺失' if q is None else f'{q:+.3f}'


def display(d,z):
    lines=[f"时间 {d['started']}    每炉另加 {z['extra']:.3f} 美元    只读观察",
           "不使用参考价、销量或假设折扣。正期望也可能单炉亏损。"]
    if z['legacy']:
        lines.append('旧 B 文件只含两次都在的材料，以这些材料作参照，无法计算消失数量。')
    else:
        lines.append(f"首批覆盖 {z['covered']} / {len(P['inputs'])} 档，去重后 {z['first']} 件，达到低价线 {z['initial']} 件。")
    if z['screen']:
        why='缺少合格的第三笔深度或凑不齐十件' if d['reason']=='no_depth' else '没有低价信号，且宽松估算仍亏逾 1 美元'
        return '\n'.join(lines+[why+'。仅做首轮筛查，未确认买单，不能判定利润。'])
    lines.append(f"两次均在 {z['unique']} 件，其中仍够便宜 {z['signals']} 件。")
    lines.extend(['','上限        完整成本      第二笔      第三笔      第四笔     实际使用件数'])
    for i,t in enumerate(z['tiers']):
        row=t['third']
        if row:
            lines.append(f"≤ {i} 件       {row['cost']:.3f}       "+'       '.join(money(x) for x in row['net'][1:4])+f"        {row['hits']}")
        else:lines.append(f"≤ {i} 件       无符合磨损、回款及第三笔要求的十件组合")
    if z['tiers'][0]['third'] and z['tiers'][2]['third']:
        before,after=(z['tiers'][i]['third'] for i in (0,2))
        lines.append('与全部低价候选撤下相比，联合余量改变 '+money(after['third']-before['third'])+' 美元。')
    lines+=['','上表按第二笔至少 +1 与第三笔保本两项中余量较小的一项选配方。']
    case=z['tiers'][2]
    if z['gap']>1.e-7:
        lines.append(f"小额钱包余款可能影响排名，成本最优性误差上界 {math.ceil(z['gap']*1000)/1000:.3f} 美元。")
    if not case['third']:return '\n'.join(lines)
    def details(title,row):
        n=row['net']
        named=row['known']
        lines.extend(['',title+'    '+'  /  '.join(g+' × '+str(v) for g,v in row['mix'].items()),
             f"净期望   第二笔 {money(n[1])}    第三笔 {money(n[2])}    第四笔 {money(n[3])}",
             f"只留可识别的不同买家    第三笔 {money(named[2])}    第四笔 {money(named[3])}"])
        lines.append(f"要兼顾第二笔，第三笔还差 {max(0.,-row['third']):.3f} 美元，"
                     +('第四笔缺失。' if row['fourth'] is None else f"第四笔还差 {max(0.,-row['fourth']):.3f} 美元。"))
        if row['third']<=e.EPS:lines.append('未通过第二、第三笔联合要求。')
        elif named[2] is None or named[2]<=e.EPS or named[1]<1:
            lines.append('按订单通过，但不同买家深度不足或回款偏低，不作盈利确认。')
        else:lines.append('仅通过模型门槛。未核验付款、交付与实际变现。')
        if n[3] is None:lines.append('第四笔缺失，不能判断。')
        elif n[3]<=e.EPS:lines.append('第四笔无法保本。')
        else:lines.append('按第四笔订单仍为正，买家独立性另看上行。')
        if row['caps']:
            v=row['caps']
            def fmt(x):return '无可用预算' if x is None or x<=0 else f'{x:.3f}'
            lines.append(f"★ 原合计 {v['observed']:.3f}    同比例降价且第二笔留 1 美元时，第三笔最多 {fmt(v['third'])}，第四笔最多 {fmt(v['fourth'])}。")
        lines.append('★ 为低价候选    来源    美元    原始磨损    名称')
        for i,(skin,site,w,cost) in enumerate(row['rows']):
            lines.append(('★ ' if i<row['hits'] else '   ')+f'{site:6}  {cost:7.3f}  {w:.9f}  {skin[len(e.ST):]}')
    details('优先保第三笔',case['third'])
    if case['fourth'] and case['fourth']!=case['third']:details('优先保第四笔',case['fourth'])
    elif case['fourth']:lines.append('第四笔优选也是上面这组。')
    if case['raw']!=case['third']:
        lines.append('只看第三笔、不要求第二笔留 1 美元时，最高净期望 '+money(case['raw']['net'][2])+' 美元。')
    lines.extend(['','费率为本项目假设。买单可能撤回，重复出现不保证能成交。','价格上限仅适用于所列十件和仓位，换磨损或渠道须重算。'])
    return '\n'.join(lines)


def delta(previous,current):
    """Compare two confirmed snapshots only for labels. Never copy an old price into a plan."""
    if not previous or previous.get('code')!='pulse' or current.get('code')!='pulse':
        return ''
    if any(d.get('kind')!='double' for d in (previous,current)):return ''
    from datetime import datetime
    if datetime.fromisoformat(current['started'])<=datetime.fromisoformat(previous['started']):return ''
    def records(d):
        rows=e.merge(prices(d['rows']))
        selected=flags(rows,references(prices(d['first'])))
        return {x.key:x.price for x in rows if x.key in selected}
    old,now=map(records,(previous,current))
    common=now.keys() & old.keys()
    return (f"与上次完整观察比，新增低价 {len(now)-len(common)} 件，重复 {len(common)} 件"
            f"（其中继续降价 {sum(now[k]<old[k] for k in common)} 件）。只用本次报价配料。\n")
