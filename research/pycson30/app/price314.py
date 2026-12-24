"""Reverse the all-FT model for one specified input. Purely hypothetical, no I/O."""
from decimal import Decimal, ROUND_CEILING
from collections import defaultdict
import struct
import math
import core314 as c
import ceiling314 as ce
import depthcheck314 as dc
import observe314 as obs

MAX_PATTERNS=90


def template(code,wear,venue,fx):
    key=obs.skin(code,wear)
    if venue not in ('W','Market')+c.DOMESTIC:raise ValueError('venue')
    scale=100 if venue in c.DOMESTIC else 1000
    unit=Decimal(scale)*Decimal(str(fx if venue in c.DOMESTIC else 1))
    item=c.offer(key,wear,venue,1.,fx)
    def anchor(ticks):
        micro=int((Decimal(ticks*c.UNIT)/unit).to_integral_value(rounding=ROUND_CEILING))
        return item[0],venue,micro,item[3]
    return anchor,scale


def eligible(active,bids,target):
    for pat in ce.patterns(active):
        if target not in dict(pat):continue
        parts=[(bids[s+str(i)],n/20) for s,n in pat for i in (0,1)]
        if any(b[2]*.9506*.98/1000<12 for b,z in parts):continue
        y=[b[2]*c.SELL/1000*z for b,z in parts]
        if max(y)>sum(y)*.45+1.e-9:continue
        second=sum(b[1]*c.SELL/1000*z for b,z in parts)
        needed=tuple((s,n-(s==target)) for s,n in pat if n>(s==target))
        yield needed,min(second-1,sum(y)),max(.1905,max(dc.LOW[s] for s,n in pat))


def ordered(rows,bids,pin,extra):
    target=dc.series(pin[0])
    present=set(dc.series(r[0]) for r in rows)|{target}
    covered=[s for s in ce.SERIES if s in present and all(len(bids.get(s+str(i),()))>=3 for i in (0,1))]
    if target not in covered:return [],covered
    q=[(dc.series(k),k,v,p/c.UNIT,w/1e9) for k,v,p,w in rows if dc.series(k) in covered]
    # For a pin already funded on the target venue, allow the cheapest nine there.
    # Any other plan pays for >=2 venues, but can use any remaining listing.
    tables=[]
    others=sorted({x[2] for x in q}-{pin[1]})
    choices=[(1,[x for x in q if x[2]==pin[1]])]
    choices.extend((2,[x for x in q if x[2] in (pin[1],venue)]) for venue in others)
    if len(others)>1:choices.append((3,q))
    for count,sub in choices:
        tabs=ce.lower_tables(sub,ce.BASE)
        tables.append((.99+extra+count*c.SITE,tabs))
    queue=[]
    for needs,aim,low in eligible(covered,bids,target):
        floor=math.inf
        for fixed,tabs in tables:
            if any(len(tabs[0][1].get(s,()))<=n for s,n in needs):continue
            val=fixed+max(sum(tab[s][n] for s,n in needs)-t*(3.795-pin[3]/1e9) for t,tab in tabs)
            floor=min(floor,val)
        if math.isfinite(floor):
            queue.append(((aim-floor+ce.EPS)/c.BUY,needs,low))
    return sorted(queue,reverse=True),covered


def best_price(rows,bids,code,wear,venue,fx=c.FX,extra=0,no_f=False,max_patterns=MAX_PATTERNS,budget=c.LIMIT,cache=None):
    """Largest passing original-currency tick for a specified pin, or a witness and
    an explicit incomplete status. Entry price is varied, never the order book."""
    c.check(c.real(extra,0,10000) and c.real(fx,1,20))
    anchor,scale=template(code,wear,venue,fx)
    least=scale//100
    pin=anchor(least)
    c.check(not (no_f and code=='F'))
    rows=[r for r in rows if r[0]!=pin[0] and (not no_f or r[0][0]!='F')]
    queue,covered=ordered(rows,bids,pin,extra)
    meta=dict(code=code,wear=wear,venue=venue,scale=scale,covered=covered,no_f=no_f,
              patterns=len(queue),tested=0,complete=True,ambiguous=0,price=None,plan=None)
    if dc.series(pin[0]) not in covered:
        meta.update(status='missing',complete=False)
        return meta
    groups=defaultdict(list)
    for k,choices in c.pool(rows).items():
        groups[dc.series(k)].append(choices)
    tables={};work=[budget];best=least-1
    try:
        for upper,needs,low in queue:
            if anchor(best+1)[2]/c.UNIT>upper:break
            if meta['tested']>=max_patterns:
                meta['complete']=False
                break
            lists=[]
            for s,n in needs:
                if s not in tables:
                    if cache is None:
                        tables[s]=c.frontier(groups[s],work)
                    else:
                        tag=tuple(tuple(g.values()) for g in groups[s])
                        if tag not in cache:cache[tag]=c.frontier(groups[s],work)
                        tables[s]=cache[tag]
                lists.append(tables[s][n])
            # Cost-minimal companions may switch when a venue minimum is crossed.
            # Re-optimize at the first tick beyond each witness. If no plan passes
            # that tick, monotonic cost rules out all higher ticks for this mix.
            while True:
                test=best+1
                if test>100000*scale:
                    meta['complete']=False
                    break
                if anchor(test)[2]/c.UNIT>upper:break
                item=anchor(test)
                pick=c.join(lists+[[(item[3],item[2],(item,))]],extra,work)
                if not pick:break
                if sum(x[3] for x in pick)/1e10<low:
                    meta['ambiguous']+=1
                    meta['complete']=False
                    break
                nine=tuple(x for x in pick if x[0]!=pin[0])
                c.check(len(nine)==9)
                def price(t):
                    return c.assess(nine+(anchor(t),),bids,extra)
                if not price(test)['pass_model']:break
                left,right=test,100000*scale+1
                while left+1<right:
                    mid=(left+right)//2
                    if price(mid)['pass_model']:left=mid
                    else:right=mid
                best=left
                meta.update(price=best/scale,plan=price(best))
            meta['tested']+=1
    except c.Exhausted:
        meta['complete']=False
    meta['status']='witness' if meta['plan'] else ('none' if meta['complete'] else 'unknown')
    return meta


def parse(value):
    code,w,v=value.strip().upper().replace('，',',').split(',')
    code,v=code.strip(),v.strip()
    if v=='MARKET':v='Market'
    wear=float(w)
    template(code,wear,v,c.FX)
    return code,wear,v


def attach(r,fx,extra,query):
    code,wear,venue=parse(query)
    offers=r['offers']+r.get('manual',[])
    rows=[c.offer(*v[:4],fx) for v in offers]
    todo=[(venue,False)]
    if venue!='W':todo.append(('W',False))
    if code!='F':todo.append((venue,True))
    reports=[]
    for site,exclude in todo:
        a=best_price(rows,r['bids'],code,wear,site,fx,extra,exclude)
        if a['plan']:
            plan=a['plan']
            plan['named_third']=c.assess(plan['items'],r.get('distinct',{}),extra)['net'][2]
        reports.append(a)
    r['reverse_price']=reports
    return reports


def card(r):
    out=['<h3>3.14.3　反算第十件的价格</h3>',
         '<p>仅作假设。按同轮九件与买单重配，目标即使未在售也能假设加入。同款同磨损从其余材料中剔除。下列情景不计入机会。</p>']
    for a in r['reverse_price']:
        mode='排除吞天巨蛇' if a['no_f'] else '允许吞天巨蛇'
        out.append(f"<p><b>{a['code']}　磨损 {a['wear']:.9f}　{a['venue']}　{mode}</b><br>")
        if a['price'] is None:
            out.append(dict(missing='目标系列缺少完整第三笔。',unknown='计算未完，未找到通过方案。',
                    none='在有完整买单的范围内，即使目标只卖 0.01 原币也没有通过方案。')[a['status']])
        else:
            b=a['plan']; named=b['named_third']
            cap='模型最高标价' if a['complete'] else '已验证标价，尚未确定最高价'
            amount=(f"¥{a['price']:.2f}" if a['scale']==100 else f"US$ {a['price']:.3f}")
            named='不足三笔' if named is None else f'{named:+.4f} 美元'
            out.append(f"{cap}　<b>{amount}</b>　{b['mix']}。整炉成本 {b['cost']:.4f} 美元，第二笔净期望 {b['net'][1]:+.6f} 美元，第三笔 {b['net'][2]:+.6f} 美元，最高占比 {b['peak']:.2%}。仅计具名不同买家第三笔为 {named}。")
            out.append('<details><summary>对应九件材料</summary><table><tr><th>材料</th><th>平台</th><th>磨损</th><th>标价折美元</th></tr>')
            for k,v,p,w in b['items'][:-1]:
                x=struct.unpack('>f',bytes.fromhex(k[1:]))[0]
                out.append(f'<tr><td>{k[0]}</td><td>{v}</td><td>{x:.10f}</td><td>{p/c.UNIT:.4f}</td></tr>')
            out.append('</table></details>')
        out.append(f"<br><small>有第三笔的系列 {' / '.join(a['covered']) or '无'}。满足报价条件且件数足够 {a['patterns']} 种配比，逐件尝试 {a['tested']} 种，磨损下界未定 {a['ambiguous']} 种。仅限全久经结果，临界标价不含额外安全垫。</small></p>")
    return ''.join(out)
