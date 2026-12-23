"""Offline, same-session step-forward analysis. No API calls or key inputs."""
from watch39 import *
from itertools import combinations
from dataclasses import dataclass

@dataclass(frozen=True)
class Packet:
    asset:tuple
    price:int
    w:F

def packet(xs):
    return Packet(tuple(x.asset for x in xs),sum(x.price for x in xs),sum(x.w for x in xs))
def fees310(p):
    if not p:return
    p['lean2']=p['gross']*.9506*.98*.99-1.03*float(CARRY)*p['ask']
    p['lean3']=None
    p['fullcap']=None
    if p['thirdStress'] is not None and min(o['q'][2]for o in p['out'])*9506*98>=12000*10000*100:
        g3=sum(o['p']*o['q'][2]/1000 for o in p['out'])
        p['lean3']=g3*.9506*.98*.99-1.03*float(CARRY)*p['ask']
        p['fullcap']=min(round(p['ceiling']*1000),threshold(round(g3*1800000),0,target=0))
    else:p['thirdStress']=None
    return p

def shortlist310(a,anchor,delta,limit):
    # Rank against the cheapest unchanged unit in the same collection.
    low={}
    for i,x in a.items():
        if i not in delta:low[x.col]=min(low.get(x.col,10**10),x.price)
    pool=[x for i,x in a.items() if i not in anchor and i in delta]
    pool.sort(key=lambda x:(F(x.price,low.get(x.col,x.price)),x.price,x.asset))
    return pool[:limit],len(pool)

def refill(a,anchor,delta,q,limit=18):
    # Every candidate must retain exactly 10-k IDs from the previous basket,
    # and add k DISTINCT changed IDs not already in that previous basket.
    if len(set(anchor))!=10:return {},0
    retained=[a[i] for i in anchor if i in a]
    add,count=shortlist310(a,anchor,delta,limit)
    if len(retained)<6 or not add:return {},count
    v=retained[0]
    cells=list(windows(v.tier,v.st,q,{x.col for x in add+retained}))
    results={}
    for k in range(1,min(4,len(add))+1):
        if len(retained)<10-k:continue
        by=defaultdict(list);choice=None
        for xs in combinations(add,k):by[tuple(sorted(x.col for x in xs))].append(packet(xs))
        indices={c:Range(arr)for c,arr in by.items()}
        kept=defaultdict(list)
        for xs in combinations(retained,10-k):
            kept[tuple(sorted(x.col for x in xs))].append(packet(xs))
        for l,h,vals in cells:
            viable={c:g for c,(g,floor) in vals.items() if floor*9506*98>=12000*10000*100}
            new=[(c,r,sum(viable[y]for y in c))for c,r in indices.items() if all(y in viable for y in c)]
            if not new:continue
            for keys,base in kept.items():
                if not all(y in viable for y in keys):continue
                oldgain=sum(viable[y] for y in keys)
                for cols,idx,inc in new:
                    if max(Counter(keys+cols).values())>6:continue
                    gross=(oldgain+inc)/1800000
                    for b in base:
                        if b.w+idx.w[-1]<=l or b.w+idx.w[0]>=h:continue
                        ins=idx.query(l-b.w,h-b.w,set())
                        if ins is None:continue
                        score=val(gross,(b.price+ins.price)/1000,200)
                        if choice is None or score>choice[0]:
                            choice=score,b,ins
        if choice is not None:
            score,b,ins=choice
            p=fees310(price39(a,b.asset+ins.asset,q))
            if not p or abs(score-p['extra'])>1e-7:raise ValueError('price verification')
            p['patch']=list(ins.asset);p['spent']=ins.price
            p['cap2']=round(p['ceiling']*1000)-b.price
            p['cap3']=None if p['fullcap']is None else p['fullcap']-b.price
            results[k]=p
    return results,count

def limits310(p,a,q):
    if not p:return []
    ten=sorted((a[i]for i in p['d']),key=lambda x:(-x.price,x.asset))
    w=sum(x.w for x in ten)
    cell=next(((l,h) for l,h,v in windows(ten[0].tier,ten[0].st,q,{x.col for x in ten}) if l<w<h),None)
    if not cell:return []
    rows=[]
    for k in range(1,5):
        lock=packet(ten[k:]);drop=packet(ten[:k])
        rows.append(dict(k=k,ids=drop.asset,spend=drop.price,cap=round(p['ceiling']*1000)-lock.price,
            cap3=None if p['fullcap']is None else p['fullcap']-lock.price,
            lo=cell[0]-lock.w,hi=cell[1]-lock.w))
    return rows

def study(data,progress=lambda text:None):
    if data.get('mode')not in set(SEED)|set(KITS):raise ValueError('mode')
    history=[];seen=set();used=set();held=Counter()
    for s,live in session(data):
        progress('复核轮次 %d / %d'%(len(history)+1,len(data['samples'])))
        prev=history[-1]if history else None
        span=(stamp(s['end'])-stamp(prev['s']['end'])).total_seconds()if prev else 0
        ok=bool(prev and 0<span<=1800)
        a={i:x for i,x in live.items() if i not in used and safe(x,'away')}
        new={i for i in a if i not in seen}if ok else set()
        cuts={i for i,x in a.items() if i in prev['live']and x.price<prev['live'][i].price}if ok else set()
        seen.update(live)
        q=Quotes(available(s['books'],held),1,False)
        confirm=fees310(price39(a,prev['nom'],q))if ok else None
        if strong(confirm):
            ids=list(confirm['d']);held.update(reserve(ids,a,q));used.update(ids)
            for i in ids:del a[i]
            q=Quotes(available(s['books'],held),1,False)
        else:confirm=None
        anchor=list(prev['p']['d']) if ok and prev['p'] else []
        old=fees310(price39(a,anchor,q))
        slots,count=refill(a,anchor,cuts|new,q)
        base,nom,_=search39(a,q,s['fixed']['cash'])
        pool=[fees310(base),old,fees310(price39(a,nom,q)),*slots.values()]
        pick=max((v for v in pool if v),key=lambda v:v['extra'],default=None)
        top=max((v for v in pool if strong(v)),key=lambda v:v['extra'],default=None)
        overlap=None
        if pick and s is data['samples'][-1]:
            spare={i:x for i,x in a.items()if i not in pick['d']}
            another=search39(spare,q,[])[0]
            if another:overlap=collide310(a,q,pick,another)
        history.append(dict(s=s,live=live,overlap=overlap,dt=span,ok=ok,new=len(new),cuts=len(cuts),eligible=count,
            active=len(a),slots=slots,prior=old,nom=list(top['d'])if top else [],p=pick,confirmation=confirm,
            limits=limits310(pick,a,q),used=len(used)))
    return history

def collide310(a,q,p,r):
    """Sell p then r. Test the second matching order independently for each output.
    Count a collision only if it is the SAME order and it can absorb just one unit."""
    if not p or not r:return
    if set(p['d'])&set(r['d']):raise ValueError('shared input')
    def ladder(v):
        t=[a[i]for i in v['d']];base=sum(x.w for x in t)/10
        for c,k in Counter(x.col for x in t).items():
            for n,w in outputs(t[0].tier,c,t[0].st,base):
                yield k/(10*len(O[t[0].tier,c])),n,q.fits(n,w)
    same=shared=gap=unknown=0
    for u,n,x in ladder(p):
        for v,m,y in ladder(r):
            if n!=m:continue
            same+=u*v
            if x[1]['tag']!=y[1]['tag'] or x[1]['remaining']>=2:continue
            shared+=u*v
            if len(y)<3 or y[2]['price']*9506*98<12000*10000*100:unknown+=u*v
            else:gap+=u*v*(y[1]['price']-y[2]['price'])/1000
    cap=val(p['gross']+r['gross'],p['ask']+r['ask'],200)
    return dict(same=same,shared=shared,unknown=unknown,loss=gap,ev=cap-gap*float(R)*.98 if not unknown else None)

def usd(m):
    return '—'if m is None else f'{m/1000:.3f}'
def local_page(hist):
    z=hist[-1];d=z['s']
    body=cards([('采集轮数',len(hist)),('可比较间隔',sum(v['ok']for v in hist)),('达到提名要求',sum(bool(v['nom'])for v in hist)),('下一轮确认',sum(bool(v['confirmation'])for v in hist))])
    body+='<section><b>只读复核</b>　独立路线全程排除 Arabesque 及可产出 Tec-9 的系列。每个系列至多六件。主判断按第二笔买单，加入进出金、换汇、占资并额外压低回款 2%。低费情景另列。破折号表示缺少材料、深度或合规配方。没有成交。</section>'
    if len(hist)==1:body+='<p class="note">只有一轮，能算当时的买单和价格上限。还无法验证新材料、买单恢复或独立机会频率。</p>'
    body+='<h2>逐轮检查</h2>'
    body+=table(['轮次','结束时间 UTC','独立材料','初见 / 降价','上轮原样 $','本轮第二笔 $','第三笔 $','低费第二笔 $','低费第三笔 $','提名','上轮确认 $'],[
      [j+1,escape(str(v['s']['end'])[:19]),v['active'],f"{v['new']} / {v['cuts']}"if v['ok']else '—',money((v['prior']or{}).get('extra')),
       *[money((v['p']or{}).get(k))for k in ('extra','thirdStress','lean2','lean3')],'是' if v['nom']else '—',money((v['confirmation']or{}).get('extra'))]for j,v in enumerate(hist)])
    body+=core_page(hist)
    if p:=z['p']:
        body+='<h2>末轮重配　·　'+escape(p['label'])+'</h2><section><p>总挂牌 $%.3f。单款最大回款贡献 %.1f%%。模型亏损概率 %.1f%%。十件总价上限按第二笔预留 $1、第三笔保本共同计算，结果为 %s 美元。</p>'%(p['ask'],100*p['peak'],100*p['loss'],usd(p['fullcap']))
        body+=table(['产物','概率','第二笔 $','第三笔 $'],[[escape(o['n']),f"{o['p']:.1%}",usd(o['q'][1]),usd(o['q'][2])if len(o['q'])>=3 else '—']for o in p['out']])
        body+=table(['本次编号','材料','磨损','挂牌 $'],[[escape(i),escape(n),escape(w),usd(price)]for i,(price,n,w)in p['d'].items()])+'</section>'
        body+='<h2>反算一至四件的采购上限</h2><section>每行先取出最贵的若干件，其他材料保持不动。新材料需保持取出部分的系列配比，归一化磨损之和严格在表内区间，报价和过滤条件仍有效。上下界向内取整到小数点后六位。金额为换入材料的合计上限，负数表示即使免费也不足。'
        body+=table(['件数','取出编号','原合计 $','第二笔留 $1','兼顾第三笔保本','归一化磨损和下限','上限'],[[r['k'],escape(' / '.join(r['ids'])),usd(r['spend']),usd(r['cap']),usd(r['cap3']),f"{math.ceil(10**6*r['lo'])/1e6:.6f}",f"{math.floor(10**6*r['hi'])/1e6:.6f}"]for r in z['limits']])+'</section>'
        if x:=z.get('overlap'):
            body+='<h2>同一笔订单能否接两件</h2><section><p>先移除优选十件，在余料中再选一炉。两炉独立抽取时，产出同一市场名称的概率 %.2f%%，争用同一笔仅剩一件容量的订单概率 %.2f%%。第三笔缺失或未达门槛的碰撞概率 %.2f%%。</p><p>按先出第一炉、再出第二炉、统一入金并提现的条件，两炉合计净期望 %s 美元。两炉分别忽略各自第一笔，仅当第二笔相同且只剩一件时，第二炉才退到第三笔。这是当前订单容量的情景测试。</p></section>'%(100*x['same'],100*x['shared'],100*x['unknown'],money(x['ev']))
    else:body+='<section>末轮未检出满足系列、逐件库存、磨损、第二笔深度和单产物最低回款条件的十件。搜索有限，不能据此断言没有机会。</section>'
    if len(hist)>1:
        body+='<h2>换入新出现或降价的材料</h2><section>仅比较相隔不超过 30 分钟的同一份累计记录。固定上一轮的 10−k 件编号，再从其他初见或降价记录换入 k 件。可换系列，按当前价格和磨损重算。候选超过 18 件时按与同系列未变动低价的比值选前 18。未检出不等于全市场不存在。'
        body+=table(['轮','候选数','换 1 件 $','换 2 件 $','换 3 件 $','换 4 件 $'],[[j+1,v['eligible'],*[money(v['slots'].get(i,{}).get('extra'))for i in range(1,5)]]for j,v in enumerate(hist) if v['ok']])
        if z['slots']:
            body+=table(['末轮换入','新编号','实价合计 $','第二笔上限 $','兼顾第三笔 $','新配比'],[[n,escape(' / '.join(v['patch'])),usd(v['spent']),usd(v['cap2']),usd(v['cap3']),escape(v['label'])]for n,v in z['slots'].items()])
        body+='</section>'
    body+='<section>提名需第二笔压力净值至少 $1，第三笔非负，单款贡献至多 45%。间隔不超过 30 分钟、下一轮同十件仍合格才模拟占用，之后剔除十件并为每个可能产物预留一份匹配订单。订单编号不同不代表买家不同。低费情景用 0 入金费、1% 提现费，未计外部转账和汇兑，不能当作实得。标准情景按材料预留 3%、回款折让 3%、卖费 2%、入金 3.9% 加 $0.35、提现 1.5% 加 $1、换汇 1%、14 天年率 5%。用于提名的第二、第三笔均要求每款卖后至少 $12，未计税费、履约失败和撤回。</section>'
    return page37('跨轮补料与订单容量',escape(d['mode'])+' · 本地复算 · 美元',body+sources()).replace('3.7　　 研究记录','3.10　　 离线复核')

CORE310=(('Glock-18 | Bullet Queen (Battle-Scarred)',F(100)),('M4A1-S | Player Two (Well-Worn)',F(84)))
def depth310(s):
    """Common quotes that match the whole tested Prisma 2 wear range."""
    q=Quotes(s['books'],1,False)
    points=[]
    for short,mul in CORE310:
        n=PFX+short
        if n not in q:continue
        low=q.fits(n,F(508,1000)*mul)
        high={o['tag']for o in q.fits(n,F(5352,10000)*mul)}
        rows=[o for o in low if o['tag']in high]
        # Equal-price order IDs have no guaranteed priority. Count aggregate
        # capacity among the orders left after excluding one entire top order.
        # Tie at the top: pessimistically exclude the largest order.
        rows.sort(key=lambda o:(-o['price'],-o['remaining'],o['tag']))
        prices=[o['price'] for o in rows[:3]]+[None]*3
        second=prices[1];units=sum(o['remaining']for o in rows[1:]if o['price']==second)
        fallback=second if units>=2 else prices[2]
        drop=100*(second-fallback)/second if fallback else None
        points.append(dict(n=short,head=prices[0],next=second,third=prices[2],units=units,fallback=fallback,drop=drop))
    return points

def core_page(hist):
    rows=[]
    for j,v in enumerate(hist,1):
        for x in depth310(v['s']):
            rows.append([j,escape(x['n']),*[usd(x[key])for key in ('head','next','third')],x['units'],usd(x['fallback']),
                          '—' if x['drop'] is None else f"{x['drop']:.2f}%"])
    if not rows:return ''
    return '<h2>Prisma 2 的两款核心产物</h2><section>按 3.10 公开样本覆盖的归一化平均磨损 0.5080 至 0.5352，保留整个区间都能接的订单。先移除一笔最高订单，同价时移除剩余数量最多的一笔。第二笔同价容量若够两件，第二件无需降价。空缺表示无法估计。此表独立观察原始轮次，不扣模拟预留，不能据此认定买单已成交或恢复。'+table(['轮','StatTrak 产物','第一笔 $','第二笔 $','第三笔 $','第二笔同价余量','第二件 $','两件间跌幅'],rows)+'</section>'
