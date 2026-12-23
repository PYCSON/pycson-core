"""Local no-Prisma-2 price and refill diagnostics. Reads anonymized JSON only."""
from refill310 import *
from functools import lru_cache
CORE311='The Prisma 2 Collection'
W311=10**10
S311=10**9
PAIR=('StatTrak™ UMP-45 | Neo-Noir (Battle-Scarred)','StatTrak™ MP5-SD | Phosphor (Battle-Scarred)')
EXPECTED={PFX+n for n in ('AK-47 | Asiimov (Well-Worn)','AWP | Neo-Noir (Field-Tested)','Glock-18 | Gold Toof (Well-Worn)','M4A1-S | Vaporwave (Field-Tested)')}
BOOST=PAIR+('StatTrak™ P250 | Epicenter (Battle-Scarred)',)
def watch_pair(a,q,boost=False):
    names=BOOST if boost else PAIR
    quotas=dict(zip(names,(5,4,1)if boost else (5,5)))
    rows={i:x for i,x in a.items()if x.full in quotas}
    counts=[sum(x.full==n for x in rows.values())for n in names]
    result=dict(counts=counts,floor=None,best=None,ub=None)
    if any(v<quotas[n]for n,v in zip(names,counts)):return result
    result['floor']=sum(sum(nsmallest(quotas[n],(x.price for x in rows.values()if x.full==n)))for n in names)/1000
    result.update(search311(rows,q,quota=quotas)[0])
    return result

def search311(a,q,anchor=(),quota=None):
    # Rank ten physical items with a price for normalized wear. For each
    # slope the best capped linear score yields an optimistic cash bound.
    # Search only this file, never claim completeness of the marketplace.
    ans={k:dict(best=None,ub=None,eligible=None)for k in ([0]if quota else [0,2,6])}
    if len(a)<10:return ans
    cols={}
    rows=defaultdict(list)
    for i,x in a.items():
        assert safe(x,'away')
        key=x.full if quota else x.col
        cols[key]=x.col
        rows[key].append((int(x.price*A*S311/1000),int(x.w*W311),i))
    x=next(iter(a.values()))
    @lru_cache(maxsize=3500)
    def options(c,m):
        return nsmallest(6,((p*W311+m*w,w,i) for p,w,i in rows[c]))
    @lru_cache(maxsize=10000)
    def check(ids):
        return fees310(price39(a,ids,q))
    # Include previous-version candidates. A new search must not discard a
    # known, still-feasible combination merely because its probe slopes differ.
    for seed in (() if quota else (a,{i:y for i,y in a.items()if y.col!=CORE311})):
        opt,nom,_=search39(seed,q,anchor)
        for ids in (tuple((opt or {}).get('d',{})),tuple(nom)):
            if not ids:continue
            n=sum(a[i].col==CORE311 for i in ids)
            v=check(ids)
            for k,z in ans.items():
                if n>k or not v:continue
                if not z['best']or v['extra']>z['best']['extra']:z['best']=v
                if strong(v)and(not z['eligible']or v['extra']>z['eligible']['extra']):z['eligible']=v
    highs={k:None for k in ans}
    for lo,hi,v in windows(x.tier,x.st,q,set(cols.values())):
        if quota and {n for c in set(cols.values()) for n,_ in outputs(x.tier,c,x.st,(lo+hi)/20)}!=EXPECTED:continue
        rates={c:math.ceil(F(g,1800000)*R*F(98,100)*S311) for c,(g,f)in v.items()if f*9506*98>=12000*10000*100}
        if len(rates)<2:continue
        rates={k:rates[c]for k,c in cols.items()if c in rates}
        l=math.floor(lo*W311)-10;h=math.ceil(hi*W311)
        for cap,z in ans.items():
            if sum(min(len(rows[c]),quota[c] if quota else cap if c==CORE311 else 6)for c in rates)<10:continue
            def at(m):
                picks=nsmallest(10,((u-rates[c]*W311,w,i)for c in rates for u,w,i in options(c,m)[:quota[c] if quota else cap if c==CORE311 else 6]))
                w=sum(x[1]for x in picks);ids=tuple(sorted(x[2]for x in picks))
                u=m*(h if m>0 else l)-sum(t[0]for t in picks)
                if l<=w<=h:
                    p=check(ids)
                    if p and (not quota or {o['n']for o in p['out']}==EXPECTED):
                        if not z['best']or p['extra']>z['best']['extra']:z['best']=p
                        if strong(p)and(not z['eligible']or p['extra']>z['eligible']['extra']):z['eligible']=p
                return w,u
            w,ub=at(0)
            if w>h or w<l:
                sign=1 if w>h else -1;left=0;right=100000000
                for step in range(18):
                    w,t=at(sign*right);ub=min(ub,t)
                    if (w<=h if sign>0 else w>=l):break
                    left=right;right*=3
                for step in range(11):
                    mid=(left+right)//2;w,t=at(sign*mid);ub=min(ub,t)
                    if (w>h if sign>0 else w<l):left=mid
                    elif l<=w<=h:break
                    else:right=mid
            highs[cap]=max(highs[cap],ub)if highs[cap]is not None else ub
    for k,z in ans.items():
        if highs[k]is not None:z['ub']=float(F(highs[k],W311*S311)-FIX)
        if z['best']:assert z['best']['extra']<=z['ub']+1e-7
    return ans

def inspect311(data,progress=lambda _:None):
    if data.get('mode')not in set(SEED)|set(KITS):raise ValueError('mode')
    out=[];seen=set();spent=set();held=Counter();nom=[];prior=None;prev={}
    for s,live in session(data):
        progress('离线重配 %d / %d，逐件计算磨损及第二笔买单上界'%(len(out)+1,len(data['samples'])))
        gap=(stamp(s['end'])-stamp(out[-1]['s']['end'])).total_seconds()if out else None
        comparable=gap is not None and 0<gap<=1800
        a={i:x for i,x in live.items()if i not in spent and safe(x,'away')}
        q=Quotes(available(s['books'],held),1,False)
        confirm=fees310(price39(a,nom,q)) if comparable else None
        if strong(confirm):
            spent.update(nom);held.update(reserve(nom,a,q))
            for i in nom:del a[i]
            q=Quotes(available(s['books'],held),1,False)
        else:confirm=None
        free={i:x for i,x in a.items()if x.col!=CORE311}
        new={i for i in free if i not in seen}if comparable else set()
        cuts={i for i,x in free.items()if i in prev and x.price<prev[i].price}if comparable else set()
        caps=search311(a,q,s['fixed']['cash'])
        keep=list(prior['d']) if comparable and prior else []
        same=fees310(price39(free,keep,q))
        slots,n=refill(free,keep,new|cuts,q,limit=18)
        pick=caps[0]
        pool=[p for p in (pick['best'],pick['eligible'],same,*slots.values())if p]
        prior=max(pool,key=lambda p:p['extra'],default=None)
        if prior:
            assert pick['ub'] is not None and prior['extra']<=pick['ub']+1e-7
            pick['best']=prior
        goal=max((p for p in pool if strong(p)),key=lambda p:p['extra'],default=None)
        nom=list(goal['d'])if goal else []
        # A tighter cap is a subset of a looser cap. Compare witnesses fairly.
        for k,j in ((0,2),(2,6)):
            v=caps[k]['best'];t=caps[j]['best']
            if v and (not t or v['extra']>t['extra']):caps[j]['best']=v
        out.append(dict(s=s,caps=caps,comparable=comparable,first=len(new),cuts=len(cuts),have=len(free),slots=slots,n=n,
            pair=watch_pair(free,q),boost=watch_pair(free,q,True),prev=same,p=prior,nom=nom,confirmation=confirm,limits=limits310(prior,free,q)))
        prev=live;seen.update(live)
    return out

def local311(hist):
    z=hist[-1];p=z['p']
    body=cards([('有效轮次',len(hist)),('末轮独立材料',z['have']),('零 Prisma 2 提名',sum(bool(x['nom'])for x in hist)),('下一轮通过',sum(bool(x['confirmation'])for x in hist))])
    body+='<section>按本次采集到的物品和第二笔匹配买单，比较 Prisma 2 最多 6 件、2 件和完全不用三种情况。三者都排除 Arabesque、可能产出 Tec-9 的系列。单系列至多 6 件。压力净值含标准费用和额外 2% 回款折让。单位为美元。</section>'
    if len(hist)==1:body+='<p class="note">只有一轮。可检查当时的净值，暂时没有跨轮补料或买单变化证据。</p>'
    body+='<h2>逐轮对照</h2><section>上界低于零，表示在本轮记录和指定估值下，即使重新配料也无法转正。上界为正不保证存在可行方案。破折号表示数据或候选不足。提名要求零 Prisma 2、第二笔压力净值至少 $1、第三笔保本并且单款贡献不超过 45%。'+table(['轮','结束 UTC','最多 6 件','最多 2 件','零件数方案','零件数上界','低费零件数','第三笔压力','提名','确认'],[
        [i,escape(v['s']['end'][:19]),*[money((v['caps'][k]['best']or{}).get('extra'))for k in (6,2,0)],money(v['caps'][0]['ub']),money((v['p']or{}).get('lean2')),money((v['p']or{}).get('thirdStress')),'是'if v['nom']else '—',money((v['confirmation']or{}).get('extra'))]for i,v in enumerate(hist,1)])+'</section>'
    if p:
        body+='<h2>末轮完全排除 Prisma 2</h2><section><b>'+escape(p['label'])+'</b><p>现有挂牌 $%.3f。要在第二笔留 $1 并使第三笔不亏，十件最高合计 $%s。第三笔缺失或不足 $12 时不计算双重价格上限。</p>'%(p['ask'],usd(p['fullcap']))
        body+=table(['产物','模型概率','第二笔','第三笔'],[[escape(o['n']),f"{o['p']:.2%}",usd(o['q'][1]),usd(o['q'][2]) if len(o['q'])>2 else '—']for o in p['out']])
        body+=table(['本地编号','材料','磨损','挂牌'],[[escape(i),escape(n),escape(w),usd(a)]for i,(a,n,w)in p['d'].items()])
        body+='<h3>替换最贵的 1 至 4 件</h3><p>保留取出部分的系列构成，替换材料归一化磨损和严格落在区间内，且买单和各项条件仍有效时，下表给出换入材料的合计价格上限。负值表示免费仍不够。</p>'
        body+=table(['换入件数','换出编号','原价','第二笔留 $1','兼顾第三笔','磨损和下限','磨损和上限'],[[r['k'],escape(' / '.join(r['ids'])),usd(r['spend']),usd(r['cap']),usd(r['cap3']),f"{math.ceil(10**6*r['lo'])/10**6:.6f}",f"{math.floor(10**6*r['hi'])/10**6:.6f}"]for r in z['limits']])+'</section>'
    else:body+='<section>末轮未找到可完整估值的零 Prisma 2 混搭。检查系列覆盖、买单深度、提现门槛及磨损范围。不能将空缺当作亏损或零回款。</section>'
    if len(hist)>1:
        body+='<h2>初见和降价材料能否补位</h2><section>保留前一轮独立配方中的 10−k 件，再换入 k 件其他初见或降价材料，可以换系列。相邻轮距 30 分钟内才比较。按相对价格取至多 18 件作为补位候选。保留原配方参加比较。'+table(['轮','独立材料','初见 / 降价','原配方','换一件','换两件','换三件','换四件'],[[i,v['have'],f"{v['first']} / {v['cuts']}" if v['comparable']else '—',money((v['prev']or{}).get('extra')),*[money(v['slots'].get(k,{}).get('extra'))for k in range(1,5)]]for i,v in enumerate(hist,1)])+'</section>'
    if z['s']['mode']=='MixST':
        body+='<h2>固定路线观察 · 危险地带与画廊</h2><section>限定 StatTrak™ 战痕累累的 UMP-45 | Neo-Noir、MP5-SD | Phosphor 和 P250 | Epicenter。只计 AK-47 和 Glock-18 为破损不堪、AWP 和 M4A1-S 为久经沙场的情形。按本轮第二笔和第三笔重算，不沿用研究报告的公开报价。价格下限只取各材料最低价，未检查磨损。上界放宽磨损要求，不能当作可执行配方。'
        for code,label in [('boost','危险地带 4 ＋ 画廊 6 · UMP 5、MP5 4、P250 1'),('pair','危险地带 5 ＋ 画廊 5 · UMP 5、MP5 5')]:
            pairs=[v[code]for v in hist]
            def diag(v):
                if v['floor']is None:return '材料不足'
                if v['ub']is None:return '无满足条件的报价区间'
                if not v['best']:return '未找到合格磨损组合'
                if v['best']['fullcap']is None:return '缺第三笔或低于门槛'
                return '已估值'
            body+='<h3>'+label+'</h3>'+table(['轮','件数（按上列顺序）','价格下限','第二笔净值上界','已找到配方','第三笔净值','兼顾两笔的挂牌上限','状态'],[[i,' / '.join(map(str,v['counts'])),'—'if v['floor']is None else f"{v['floor']:.3f}",money(v['ub']),money((v['best']or{}).get('extra')),money((v['best']or{}).get('thirdStress')),usd((v['best']or{}).get('fullcap')),diag(v)]for i,v in enumerate(pairs,1)])
        body+='</section>'
    body+=core_page(hist)
    body+='<section>第二笔指跳过最高匹配订单后的一笔，买家可能相同。下一轮同十件仍合格才模拟占用材料和各产物的一份买单容量。未成交，不据此推断真实补单速度。压力模型用材料加价 3%、卖费 2%、回款折让 3%、额外折让 2%、入金 3.9% 加 $0.35、提现 1.5% 加 $1、换汇 1%、年率 5% 占资 14 天。低费用零入金费、1% 提现费、无换汇或固定费。税费、撤回等未计。仅覆盖已采集的材料和买单。</section>'
    return page37('减少 Prisma 2 依赖',escape(z['s']['mode'])+' · 离线逐轮复核',body+sources()).replace('3.7　　 研究记录','3.11　　 独立路线').replace('零件数方案','不含 Prisma 2').replace('零件数上界','独立上界').replace('低费零件数','独立低费')
