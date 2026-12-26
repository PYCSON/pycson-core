"""Optional 3.15.1 B acquisition. Two names, at most three supplemental pages total.
Only IDs reach the original double check. No API data stored by this module."""
from collections import Counter
from datetime import datetime
import http.client
import ssl
import json
import urllib.parse

import collector as wx
import observe314 as obs
import engine315 as e
import watch314 as watch

B=e.profile('fowl')
P=next(n for n,(g,*_) in B['inputs'].items() if g=='Glove')
M=next(n for n,(g,*_) in B['inputs'].items() if g=='Dreams & Nightmares')
TOKENS={n:n.rsplit(' (',1)[0] for n in (P,M)}
CAP=100


def page(key,name,cursor):
    if (wx.root/'OFFLINE_ONLY').is_file():
        raise wx.Problem('OFFLINE_FIXTURE')
    query=dict(api=key,game='csgo',exterior='FT',search=TOKENS[name],
               order_by='price',order='asc',limit=CAP)
    if cursor is not None:
        query['cursor']=cursor
    conn=http.client.HTTPSConnection('api.waxpeer.com',context=ssl.create_default_context(),timeout=25)
    try:
        conn.request('GET','/v2/get-items-list?'+urllib.parse.urlencode(query),headers={'Accept':'application/json'})
        reply=conn.getresponse()
        if reply.status==429:
            raise wx.Limited(max(260,wx.wait_hint(reply)+2))
        if reply.status!=200:
            raise wx.Problem('DISCOVERY_HTTP')
        body=reply.read(4000001)
        wx.require(len(body)<=4000000)
        return json.loads(body)
    finally:
        conn.close()


def discover(key,initial,pace):
    refs=dict(initial)
    stats={}
    for n,label in [(P,'P90'),(M,'MP7')]:
        pages,new=0,0
        cursor=None
        more=True
        for i in ((1,) if n==P else (1,2)):
            pace.check()
            pace.notify(f'B 定向扩搜 · {label} 第 {i} 页')
            record=page(key,n,cursor)
            pace.count+=1
            pages+=1
            wx.require(type(record) is dict and record.get('success') is True)
            rows,more=record.get('items'),record.get('has_more')
            wx.require(type(rows) is list and len(rows)<=CAP and type(more) is bool)
            for row in rows:
                wx.require(type(row) is dict)
                if row.get('name')!=n or row.get('unlock_at') or row.get('send_until'):
                    continue
                ident=str(row.get('item_id',''))
                if not obs.numeric(ident):
                    continue
                if ident in refs and refs[ident]!=n:
                    raise wx.Problem('COLLISION')
                if ident not in refs:
                    refs[ident]=n
                    new+=1
            nxt=record.get('next_cursor')
            if more:
                wx.require(type(nxt) is str and 0<len(nxt)<=2048 and nxt!=cursor and len(rows)>0)
                cursor=nxt
            pace.pause(4)
            if not more:
                break
        stats[label]=dict(pages=pages,new=new,more=more)
    wx.require(len(refs)<=1000)
    return refs,stats


def score(d,extra):
    if d.get('format')!='check315' or d.get('kind')!='double' or d.get('code')!='fowl' or d.get('reason')!='checked':
        raise ValueError('full B required')
    t=datetime.fromisoformat(d['started'])
    stamps=d['pass_seconds']
    if (t.tzinfo is None or stamps[0]!=0 or e.amount(d['elapsed'])+2<stamps[-1]
            or d['market_calls'] not in (0,2) or
            (d['market_calls']==0 and any(row[1]!='W' for row in d['rows']))):
        raise ValueError('metadata')
    watch.aligned([t.timestamp()+e.amount(v) for v in stamps],[])
    if any(set(d[z])!=set(B['outputs']) or any(type(a) is not list or len(a)>5 for a in d[z].values())
           for z in ('book','known')):
        raise ValueError('incomplete titles')
    en=e.Engine('fowl',d['rows'],focus=P,six=True)
    return en.quote(d['book'],extra=extra,known=d['known'])


def cap(z,extra,days=7):
    """Sufficient eight-slot ceiling for this one W plan, holding wear fixed.
    Try all pairs of MP7 so the residue keeps the correct minimum charge."""
    from itertools import combinations
    if any(s!='W' for _,s,*_ in z['inputs']):
        return None
    ps=[v for n,s,w,v in z['inputs'] if n==P]
    ms=[(v,w) for n,s,w,v in z['inputs'] if n==M]
    if len(ps)!=6 or len(ms)<2:
        raise ArithmeticError('wrong quota')
    ret=z['cost']+z['net'][2]
    original=sum(v for n,s,w,v in z['inputs'])
    options=[]
    for pair in combinations(ms,2):
        principal=sum(ps)+sum(v for v,w in pair)
        support=e.expense({'W':original-principal},extra)
        carry=1+.05*(14+days)/365
        budget=(ret+1-support)/carry
        even=(ret-support)/carry
        options.append((1-budget/(principal*1.039),budget,even,tuple(w for v,w in pair)))
    return min(options)


def view(d,extra):
    if d['code']!='fowl' or d['kind']!='double':
        return ''
    result=score(d,extra)
    counts=Counter(x[0] for x in d['rows'] if x[1]=='W')
    out=['B 专项　6 件 P90 ＋ 至少 2 件 MP7　·　原始报价单独计算',
         f'双次保留 W 报价　P90 {counts[P]} 行　MP7 {counts[M]} 行']
    stats=d.get('width')
    if stats:
        for k in ('P90','MP7'):
            z=stats[k]
            out.append(f"{k} 扩搜 {int(z['pages'])} 页　新增候选 {int(z['new'])} 件　"+
                       ('仍有后页' if z['more'] else '已到返回末页'))
    z=result['safe_third']
    if z is None:
        out.append('无满足磨损、第三笔覆盖和集中度条件的组合。不能据此判断全市场。')
    else:
        net=z['net']
        mix=z['mix']
        out.append('　'.join(f'{k} × {q}' for k,q in mix.items() if q))
        out.append(f"完整成本 {z['cost']:.3f}　第三笔 {net[2]:+.3f}　第四笔 "+
                   ('缺数据' if net[3] is None else f"{net[3]:+.3f}"))
        out.append(f"还需节省 {max(0.,-1-net[2]):.3f} 美元达到亏损 1 美元以内"
                   +f"　回本还差 {max(0.,-net[2]):.3f} 美元")
        out.append('三位不同买家覆盖不足' if z['known_third'] is None else
                   f"按已知不同买家重估第三笔 {z['known_third']:+.3f}")
        procurement=z['cost']-.99-extra
        if procurement>0:
            out.append('若回款、配比和固定支出不变，整炉采购需降 '+
                       f"{max(0.,-1-net[2])/procurement:.2%} 达标，"+
                       f"{max(0.,-net[2])/procurement:.2%} 回本。")
        threshold=cap(z,extra)
        if threshold:
            import math
            rate,goal,even,pair=threshold
            out.append('保持本组磨损，六件 P90 和两件 MP7 提前七天，含买入费用的合计预算')
            if goal<=0:
                out.append('其余支出已超出目标。')
            else:
                out.append(f"亏损控制在 1 美元内 ≤ {math.floor(goal*100)/100:.2f} 美元"
                           + (f"　回本 ≤ {math.floor(even*100)/100:.2f} 美元" if even>0 else "　无法回本"))
                out.append(f"八件相对原价含比例入金费用需节省约 {max(rate,0.):.2%}。金额为条件测算。")
        out.append('本次选入的材料　·　站点 / 简称 / 原始磨损 / 挂牌美元　★ 对应八件预算')
        tags={P:'P90',M:'MP7'}
        for name,site,w,price in sorted(z['inputs']):
            marker='★' if threshold and (name==P or (name==M and w in pair)) else '　'
            out.append(f"{marker} {site}　{tags.get(name,name.split(' | ')[0])}　{w:.9f}　{price:.3f}")
        if not result['certified']:
            out.append('双站费用最优性未证，只列可行组合。')
    return '\n'.join(out+['未计入任何模拟降价。仍需核实成交与解锁后回款。','原 3.15 配方另列如下。',''])
