"""3.15.3. One common read-only book; rank is an order, not a venue.
References are cost comparisons only. Never make a basket out of archived offers.
"""
import math
import time
from datetime import datetime
from collections import Counter

import collect315 as io
import engine315 as e

w, wx = io.w, io.wx
C, G, H, P, D = 'CS20', 'Glove', 'Chroma 2', 'Prisma', 'Dreams & Nightmares'


def title(n, k):
    return e.ST+n+' ('+e.target.GRADES[k]+')'


INPUTS = {title(n,k):(g,a,b) for g,n,a,b,ks in [
    (C,'AUG | Death by Puppy',0,.4,[2]),
    (G,'P90 | Shallow Grave',0,.75,[2,3,4]),
    (H,'FAMAS | Djinn',0,1,[2,3,4]),
    (P,'AUG | Momentum',.05,1,[4]),
    (P,'XM1014 | Incinegator',.14,.65,[4]),
    (P,'R8 Revolver | Skull Crusher',.25,.8,[4]),
    (D,'MP7 | Abyssal Apparition',0,1,[4]),
    (D,'Dual Berettas | Melondrama',0,1,[2])
] for k in ks}

SKINS = {
    C:[('AWP | Wildfire',.01,.7),('FAMAS | Commemoration',0,.5)],
    G:[('M4A4 | Buzz Kill',0,.7),('SSG 08 | Dragonfire',0,.5)],
    H:[('M4A1-S | Hyper Beast',0,1),('MAC-10 | Neon Rider',0,.45)],
    P:[('Five-SeveN | Angry Mob',0,.7),('M4A4 | The Emperor',0,.8)],
    D:[('AK-47 | Nightwish',0,1),('MP9 | Starlight Protector',0,.8)]}
# Reference bills include procurement charges and carry but no selling fee.
ROUTES = {
    '631':({C:6,P:3,G:1},47.501),
    '721':({C:7,G:2,H:1},53.725),
    '811':({H:8,P:1,D:1},74.235),
    '8D':({H:8,D:2},74.083),
    '8P':({H:8,P:2},74.430)}


# Separately observed cash listings. These never enter the live screen.
LATER = {'631':47.859,'721':54.256,'811':75.237,'8D':75.278,'8P':75.441}


def profile(code):
    mix,_ = ROUTES[code]
    grades = {C:(3,2), G:(2,2), H:(4 if C in mix else 3,2),
              P:(2,3 if C in mix else 2), D:(3,2)}
    return dict(allocation=mix,inputs={n:v for n,v in INPUTS.items() if v[0] in mix},
                outputs={title(n,k):(g,a,b,k) for g in mix
                         for (n,a,b),k in zip(SKINS[g],grades[g])})


OUT = {n:t for code in ROUTES for n,t in profile(code)['outputs'].items()}
PANEL = dict(inputs=INPUTS,outputs=OUT)
WILDFIRE = title('AWP | Wildfire',3)
MEDAL = title('FAMAS | Commemoration',2)


def capture(key,extra,notify,stop):
    """Keep collecting the sell book even when the wallet has no materials."""
    if not key or len(key)>512:
        raise ValueError('key')
    e.amount(extra)
    pace = io.Meter(notify,stop)
    tick = time.monotonic()
    pace.deadline = tick+180
    pace.check()
    notify('定位 12 种材料外观')
    refs = w.discover(key,PANEL)
    pace.count += 1
    pace.pause(4)
    names = list(OUT)
    clock,offers,orders = [],[],[]
    start = time.monotonic()
    for j in (1,2):
        clock.append(time.time())
        stage = f'第 {j}/2 次'
        raw = pace.call(key,stage+' · 逐件挂牌',ids=list(refs)) if refs else []
        offers.append(w.listed(PANEL,refs,raw))
        orders.append(wx.read(key,names,False,pace,stage+' · 12 款求购'))
        clock.append(time.time())
        if j==1:
            pace.pause(25,'观察买单是否撤回')
    own = {r['id'] for r in wx.read(key,names,True,pace,'剔除自己的买单')}
    clock[-1] = time.time()
    w.aligned(clock,[])
    if abs(clock[-1]-clock[0]-(time.monotonic()-start))>2:
        raise wx.Problem('CLOCK')
    book,known = w.depth(PANEL,*orders,own,5)
    rows = io.clean(w.stable(*offers))
    pace.check()
    return dict(format='check315',kind='double',code='gate',version='3.15.3',extra=extra,
                book=book,known=known,rows=rows,started=datetime.fromtimestamp(
                    clock[0],io.ZONE).isoformat(timespec='seconds'),
                pass_seconds=[round(t-clock[0],4) for t in clock],
                elapsed=round(time.monotonic()-tick,4),wx_calls=pace.count,market_calls=0)


def validate(d):
    if (d['format'],d['kind'],d['code'],d['version'])!=('check315','double','gate','3.15.3'):
        raise ValueError('format')
    e.amount(d['extra'])
    stamp = datetime.fromisoformat(d['started'])
    t = d['pass_seconds']
    if stamp.tzinfo is None or len(t)!=4 or t[0]!=0 or any(e.amount(x)>180 for x in t):
        raise ValueError('clock')
    w.aligned([stamp.timestamp()+x for x in t],[])
    if not t[-1]-.01 <= e.amount(d['elapsed']) <= 180.01:
        raise ValueError('elapsed')
    for b in (d['book'],d['known']):
        if set(b)!=set(OUT) or any(type(v)!=list or len(v)>5 for v in b.values()):
            raise ValueError('coverage')
        e.ladder(PANEL,b)
    for n,seq in d['known'].items():
        if len(seq)>len(d['book'][n]) or any(x>y for x,y in zip(seq,d['book'][n])):
            raise ValueError('buyer depth')
    if len(d['rows'])>600 or any(r[1]!='W' for r in d['rows']):
        raise ValueError('rows')
    return e.merge(e.item(PANEL,r) for r in d['rows'])


def cheapest(p,items,limit=4500000):
    # Lowest face. For a single wallet this also minimizes the invoice.
    lo,hi = e.target.limits(p)
    a,b = math.ceil(lo*10*e.UNIT),math.ceil(hi*10*e.UNIT)
    work = e.Work(limit)
    tables = []
    for g,num in p['allocation'].items():
        rows = [x for x in items if x.skin in p['inputs'] and p['inputs'][x.skin][0]==g]
        if len(rows)<num:
            return None
        layer = e.pieces(rows,num,a,b,work)[num]
        if not layer:
            return None
        tables.append(layer)
    state = e.ZERO
    for layer in sorted(tables,key=len):
        state = e.join(state,layer,a,b,work)
    for price,wear,picks in state:
        if a<=wear<b:
            paid=Counter()
            for x in picks:
                paid[x.site]+=x.price/1000
            return dict(items=[x.export() for x in picks],mean=wear/(10*e.UNIT),
                        bill=e.expense(paid)-.99)
    return None


def marks(p,book,bill,extra):
    weights = e.weight(p,p['allocation'])
    def value(n,j):
        return e.SELL*book[n][j]-.99
    # Deduct the fixed fee exactly once. Each contract produces one skin.
    income = [sum(wt*value(n,j) for n,wt in weights.items())
              if all(len(book[n])>j for n in weights) else None for j in range(4)]
    q = [r-extra-bill if r is not None and bill is not None else None for r in income]
    peak = floor = cap3 = cap4 = loss = None
    if income[2] is not None and income[2]>0:
        peak = max(wt*value(n,2) for n,wt in weights.items())/income[2]
        floor = min(value(n,2) for n in weights)
        cap3 = min(income[1]-1.,income[2])-extra
        if income[3] is not None:
            cap4 = min(cap3,income[3]-extra)
        if bill is not None:
            loss = sum(wt for n,wt in weights.items() if value(n,2)<bill+extra)
    eligible = bool(peak is not None and floor>=12 and peak<=.45 and bill is not None
                    and q[1]>=1. and q[2]>1e-7)
    return dict(net=q,cap3=cap3,cap4=cap4,peak=peak,floor=floor,loss3=loss,
                gate3=eligible,gate4=eligible and q[3] is not None and q[3]>=0,
                missing3=[n for n in weights if len(book[n])<3],
                missing4=[n for n in weights if len(book[n])<4])


def wildfire(p,book,bill,extra):
    # Hold other outputs at their own observed rank. No imputation.
    if bill is None or WILDFIRE not in p['outputs']:
        return None
    weights = e.weight(p,p['allocation'])
    wt = weights[WILDFIRE]
    result = {}
    for j in (2,3):
        if any(len(book[n])<=j for n in weights):
            continue
        other = sum(w*(e.SELL*book[n][j]-.99) for n,w in weights.items() if n!=WILDFIRE)
        gross = ((bill+extra-other)/wt+.99)/e.SELL
        result[j+1] = dict(observed=book[WILDFIRE][j],breakeven=max(0.,gross))
    return result


def run(d,extra=None):
    items = validate(d)
    extra = d['extra'] if extra is None else e.amount(extra)
    table = {}
    for code,(_,reference) in ROUTES.items():
        p = profile(code)
        try:
            hit = cheapest(p,items)
            status = 'matched' if hit else 'unfilled'
        except e.Budget:
            hit,status = None,'budget'
        bill = hit['bill'] if hit else None
        table[code] = dict(status=status,combo=hit,order=marks(p,d['book'],bill,extra),
                           buyers=marks(p,d['known'],bill,extra),reference=reference,
                           wildfire=wildfire(p,d['book'],bill,extra))
    return table


def display(d,extra=None):
    def money(x):
        return '缺' if x is None else f'{x:+.3f}'
    table = run(d,extra)
    text = [d['started']+'   美元 / 炉   只读核验',
            '同一平台两次都出现的订单。数量不拆单，缺价不补零。',
            '久经 FAMAS Commemoration 订单价   '+' / '.join(map(money,d['book'][MEDAL])),
            '破损 AWP Wildfire 订单价   '+' / '.join(map(money,d['book'][WILDFIRE])),
            '成本上限按第二笔净值至少 1、第三笔严格为正计算，第四笔另要求不亏。',
            '还要满足单项净回款 ≥ 12、最高贡献 ≤ 45%。历史采购价只供比较。','']
    for code,r in table.items():
        q,b = r['order'],r['buyers']
        label = {'matched':'配齐','unfilled':'缺料或磨损不符','budget':'计算超限，已丢弃'}[r['status']]
        verdict = ('第三、四笔通过' if q['gate4'] else '仅第三笔通过' if q['gate3'] else '未通过')
        text += [f"{code}   {label}   {verdict}   第三笔 {money(q['net'][2])}   第四笔 {money(q['net'][3])}",
                 f"采购上限   三笔 {money(q['cap3'])}   四笔 {money(q['cap4'])}   两组历史采购 {r['reference']:.3f} / {LATER[code]:.3f}",
                 '独立买家   '+('第四位也通过' if b['gate4'] else '第三位通过' if b['gate3'] else '不足或未通过')]
        if r['combo']:
            text += [f"当次采购 {r['combo']['bill']:.3f}   归一化均磨 {r['combo']['mean']:.6f}"]
        if r['wildfire']:
            text.append('其余产物不变，野火单项保本价   '+'   '.join(
                f"第{j}笔 {v['breakeven']:.4f}" for j,v in r['wildfire'].items()))
        if q['missing4']:
            text.append('未满四笔   '+'、'.join(n[10:] for n in q['missing4']))
        text.append('')
    text.append('仅为快照推算。买家可能重合，未计未来撤单与行情变化。')
    return '\n'.join(text)


def prior_report(d,extra=None):
    """Use 3.15.2 pulse data only within its own time window.
    Compare each wallet alone and a face-minimum, re-billed combined basket.
    Mixed-wallet search returns a feasible witness, not an optimality proof.
    """
    import pulse315 as pulse
    if d['code'] not in ('pulse','fowl'):
        raise ValueError('legacy type')
    fee = e.amount(d['extra'] if extra is None else extra)
    checked = pulse.verify(d,fee)
    if checked['screen']:
        return {'screen':True}
    out = {}
    for code,b,glove,dream,snake in [('3322',2,3,3,2),('532',3,2,5,0)]:
        mix = {D:dream,G:glove,'Breakout':b}
        if snake:
            mix['Snakebite']=snake
        p = dict(allocation=mix,**{k:{n:v for n,v in pulse.P[k].items() if v[0] in mix}
                                   for k in ['inputs','outputs']})
        items = pulse.prices(d['rows'])
        candidates = []
        stopped = False
        for venue in ('W','Market','both'):
            scope = e.merge(x for x in items if venue=='both' or x.site==venue)
            try:
                result = cheapest(p,scope)
            except e.Budget:
                stopped = True
                continue
            if result:
                paid = Counter()
                for _,site,_,x in result['items']:
                    paid[site]+=x
                result['bill'] = e.expense(paid)-.99
                candidates.append(result)
        best=min(candidates,key=lambda z:z['bill']) if candidates else None
        bill=best['bill'] if best else None
        out[code]=dict(combo=best,partial=stopped,
                       order=marks(p,d['book'],bill,fee),buyers=marks(p,d['known'],bill,fee))
    return out


def replay_text(d,extra=None):
    if d.get('code')=='gate':
        return display(d,extra)
    z=prior_report(d,extra)
    if z.get('screen'):
        return '3.15.2 仅完成第一次预筛，未产生双次快照。不能验证第三、第四笔。请保留原文件。'
    def fmt(n):
        return '缺' if n is None else f'{n:.3f}'
    lines=[d['started']+'   旧快照独立重算   美元 / 炉',
           '3322 为梦魇 3、手套 3、蛇噬 2、突围 2。532 为梦魇 5、突围 3、手套 2。',
           '仅用该文件中的两次报价。跨钱包结果是候选，可能还有更省的组合。','']
    for code,r in z.items():
        a=r['order']
        lines += [f"{code}   第三笔 {fmt(a['net'][2])}   第四笔 {fmt(a['net'][3])}",
                  f"第三笔采购上限 {fmt(a['cap3'])}   第四笔采购上限 {fmt(a['cap4'])}"]
        if r['combo']:
            bill=r['combo']['bill']
            lines.append(f"含费采购 {bill:.3f}   归一化均磨 {r['combo']['mean']:.6f}")
            lines.append('订单门槛   '+('第四笔也通过' if a['gate4'] else '仅第三笔通过' if a['gate3'] else '未通过'))
            lines.append('买家门槛   '+('第四位也通过' if r['buyers']['gate4'] else '第三位通过' if r['buyers']['gate3'] else '不足或未通过'))
            for j in (3,4):
                cap=a['cap'+str(j)]
                if cap is not None and bill>cap:
                    lines.append(f'第 {j} 笔还差 {bill-cap:.3f} 美元，另须满足单项约束。')
        else:
            lines.append('未配齐，不能确认收益。')
        if r['partial']:
            lines.append('部分搜索超限，相关分支已丢弃。')
        lines.append('')
    return '\n'.join(lines)
