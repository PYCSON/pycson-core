"""Local 3.7 / 3.8 replay. Every nomination precedes its confirmation."""
from discover37 import *
from dash37 import page37,table,money,cards,sources
from reverse38 import *
from view import session
from html import escape
ALT=load(ROOT/'seed38.gz')
for mode,cfg in ALT.items():
    SEED[mode]=CONFIG[mode]=cfg;FORM[mode]='PYCSON38'
def guardplan(a,ids,q):
    if not ids or len(set(ids))!=10 or any(i not in a for i in ids):return
    t=[a[i]for i in ids]
    if evaluate(t,q) is None:return
    v=report(t,q)
    if all(len(o['q'])>=3 for o in v['out']):
        v['third']=val(sum(o['p']*o['q'][2]/1000 for o in v['out']),v['ask'])
    else:v['third']=None
    # A single funded run may fail the cash-out minimum.
    v['gate']=min(o['q'][q.rank]for o in v['out'])*.98*.97*.98>=12000
    v['away']=all(x.col!=ARAB for x in t)
    v['toploss']=max(o['q'][q.rank]*o['p']for o in v['out'])/1000
    v['worst']=val(v['gross']-.10*v['toploss'],v['ask'])
    return v
def firm(v):
    return bool(v and v['extra']>=1 and v['gate'])
def descriptor(row,a):
    i=row['slot']
    if not i or i not in a:return None
    x=a[i];n=unpack(x.full)[0];_,_,l,h=I[n]
    left,right=[float((l+F(row[b])*(h-l))/100)for b in ('lo','hi')]
    return dict(title=n,band=x.full,low=left,high=right,cap=row['cap'],base=row['base'],price=x.price,exit=row['exit_ok'])
def follow(rows,prior,a,q,changed):
    events={};good=set()
    for x in changed:
        for r in rows:
            if x.col!=r['c'] or x.asset in r['ids'] or x.price>r['cap'] or not F(r['lo'])<x.w<F(r['hi']):continue
            ids=r['ids']+[x.asset];events[x.asset]=True
            v=guardplan(a,ids,q)
            if firm(v):good.add(tuple(sorted(ids)))
    return len(events),sorted(good)
def analyse(data,progress=lambda s:None,hist=None):
    m=data['mode']
    require(m in SEED and data['format']==FORM[m]+'_WATCH','mode')
    out=list(hist or []);used=set();held=Counter();seen=set()
    if out:
        require(len(out)+1==len(data['samples'])and out[-1]['s'] is data['samples'][-2],'sequence')
        seq=session({**data,'samples':data['samples'][-2:]})[-1:]
    else:seq=session(data)
    for z in out:
        seen.update(z['active']);used.update(z['filled']);held.update(z['tags'])
    for j,(s,active) in enumerate(seq,len(out)):
        progress('第 %d 轮 · 重算材料、第二笔买单和风险条件'%(j+1))
        a={i:x for i,x in active.items() if safe(x) and i not in used}
        prev=out[-1]if out else None
        ok=bool(prev and 0<(stamp(s['end'])-stamp(prev['s']['end'])).total_seconds()<=1800)
        new=[x for i,x in a.items()if i not in seen] if j else []
        cuts=[x for i,x in a.items()if ok and i in prev['active'] and x.price<prev['active'][i].price]
        seen.update(active)
        b=available(s['books'],held);q=Quotes(b,1,False);filled=[];tags=[]
        v=guardplan(a,prev['nom'],q) if ok else None
        if firm(v):
            filled=list(v['d']);tags=reserve(filled,a,q);held.update(tags);used.update(filled)
            for i in filled:del a[i]
            b=available(s['books'],held);q=Quotes(b,1,False)
        changed=[x for x in new+cuts if x.asset in a]
        hits,candidates=follow(prev['menu'],prev,a,q,changed) if ok else (0,[])
        twin=set()
        if ok:
            for r,x,y in pair_hits([r for r in prev['pairs'] if set(r['ids'])<=a.keys()],changed):
                twin.add(tuple(sorted(tuple(r['ids'])+(x.asset,y.asset))))
            candidates=sorted(set(candidates)|{ids for ids in twin if firm(guardplan(a,ids,q))})
        r=best(a,q,shock=200,limit=24000)
        fallback=r['p'] and list(r['p']['d'])
        picked=guardplan(a,fallback,q)
        pool=[guardplan(a,ids,q)for ids in candidates]
        eligible=[x for x in pool+[picked]if firm(x)]
        nom=list(max(eligible,key=lambda x:x['extra'])['d'])if eligible else []
        away=a if all(x.col!=ARAB for x in a.values())else {i:x for i,x in a.items()if x.col!=ARAB}
        alt=r if len(a)==len(away) else best(away,q,shock=200,limit=18000)
        seeds=[z['p']['d']for z in [r,alt]if z['p']]
        menu,stats=scan(a,q,seeds,limit=120)
        pairs=paired_rows(menu,a,200)
        focus=shortlist(menu)
        desc=[];names=[]
        for z in focus+sorted(menu,key=lambda z:(not z['exit_ok'],(z['price']or 10**9)/z['cap'])):
            y=descriptor(z,a)
            if not y or y['title']in names:continue
            names.append(y['title']);desc.append(y)
            if len(desc)>=7:break
        watch=[v['band']for v in desc]
        for z in (focus or menu)[:4]:watch.extend(a[i].full for i in z['ids'])
        row=dict(s=s,active=active,dt=ok,nom=nom,filled=filled,tags=tags,confirm=v if filled else None,used=len(used),
            new=len(new),cuts=len(cuts),hits=hits,live=len(candidates),pick=picked,ind=alt['p'],menu=menu,stats=stats,
            desc=desc,pairs=pairs,twins=len(twin),focus=len(focus),watch=list(dict.fromkeys(watch)),partial=any(z['status']=='NODE_LIMIT'for z in (r,alt)),removed=sum(old(x)for x in active.values()))
        out.append(row)
    return out
def display38(title,sub,b):
    return page37(title,sub,b).replace('3.7　　 研究记录','3.8　　 反向捡漏')
def page(h):
    z=h[-1];counts=sum(bool(u['filled'])for u in h)
    windows24=sum(1 for i,u in enumerate(h) if i==0 or not u['dt'])
    elapsed=(stamp(z['s']['end'])-stamp(h[0]['s']['end'])).total_seconds()/3600
    a=cards([('样本轮数',len(h)),('覆盖时长',f'{elapsed:.2f} h'),('新料触线轮次',sum(bool(u['hits'] or u['twins'])for u in h)),('跨轮确认',counts)])
    a+='<section>默认排除旧 Falak 和能产出 Tec-9 的系列。报价按第二条匹配订单，净期望扣入金、卖费、提现、汇损与资金占用。压力列在回款折让之外再降 2%。仅统计压力后至少 $1、全部产物单独达到 $12 提现线且下一轮仍合格的候选。实际成交和解锁后的价格尚未验证。'
    if elapsed<24 or windows24>1:a+='<p class="note">未覆盖完整连续一天，不推算日均。超过 30 分钟的间隔不作确认。</p>'
    a+='</section><h2>每轮搜索</h2><section><p>首轮建立基准，后续仅统计本次文件首次出现或较上轮降价的材料。触线是命中上一轮预设阈值，单件触线按材料计，双件按八件仍在的不同十件组合计，均需复核整篮及买单。提名后下一轮同十件复核，确认后扣除材料和各产物一份订单容量。每轮最多确认一组。缺价标为 — 。</p>'
    rows=[]
    for u in h:
        p=u['pick']
        rows.append([when(u['s']['end']),len(u['active']),u['removed'],u['new'],u['cuts'],u['hits'],u['twins'],u['live'],money(p and p['ev']),money(p and p['extra']),money(p and p['third']),money(u['ind']and u['ind']['extra']),'是' if u['nom'] else '—','是' if u['filled'] else '—','部分' if u['partial']else '—'])
    a+=table(['时间','在售','排除原件','新','降','单件触线','双补触线','通过配方','净期望','压力后','第三笔','去系列压力后','提名','确认','截断'],rows)+'</section>'
    a+='<h2>下一轮关注价</h2><section>下表按一件新料替换，另外九件保留当轮报价。显示特定皮肤的实际磨损区间，不限制为当前外观名。触发价已要求再跌 2% 后留 $1。阈值是当前组合的条件价格，非全局最优。'
    a+=table(['材料','磨损下限','上限','样本挂牌','保本价','触发价','提现门槛'],[[escape(x['title']),f"{x['low']:.7f}",f"{x['high']:.7f}",*(f"{x[k]/1000:.3f}"for k in ('price','base','cap')),'满足' if x['exit']else '有缺口']for x in z['desc']]) if z['desc']else '<p>本轮没有可展示的正阈值与在售对照。可能受报价、磨损或费用约束。</p>'
    a+='</section>'
    a+='<h2>两件一起降价</h2><section><p>保留八件，另外两件都须新出现或降价。示例列出原皮肤，允许各自在同一收藏品内替换。两件归一化磨损之和须严格落在区间内，组合价格须不高于上限。所有价格均为美元。单件监控优先使用限制底料重复的短名单，本轮选入 %d 条，同一件底料最多出现三次。</p>'%z['focus']
    duo=[]
    for r in z['pairs'][:6]:
        duo.append([' + '.join(escape(z['active'][i].full)for i in r['trigger']),f"{float(F(r['lo'])):.6f}",f"{float(F(r['hi'])):.6f}",f"{r['paid']/1000:.3f}",f"{r['cap']/1000:.3f}",'满足'if r['ok']else'有缺口'])
    a+=(table(['材料对照','和下限','和上限','原合计','合计上限','提现门槛'],duo)if duo else '<p>本轮没有双补对照。</p>')+'</section>'
    if p:=z['pick']:
        a+='<h2>最近一轮候选</h2><section><p>'+escape(p['label'])+'</p><p>十件挂牌 $%.3f。最大产物贡献 %.1f%%。仅该产物跌一成后净期望 %s。'% (p['ask'],p['peak']*100,money(p['worst']))+'</p>'
        a+=table(['报告内编号','材料','磨损','挂牌 $'],[[escape(i),escape(n),escape(w),p/1000]for i,(p,n,w)in p['d'].items()])+'</section>'
    a+='<section>按材料加价 3%、卖费 2%、回款折让 3%、入金 3.9% 加 $0.35、提现 1.5% 加 $1、换汇 1%、年率 5% 占用 14 天。未计税、撤回和履约损失。搜索按比例成本优化后另扣最低入金差额。去系列列排除整个 Arabesque。匿名订单不等于独立买家。候选和提名可能不同。</section>'
    return display38('反向捡漏与跨轮验证','离线模型　·　逐件排重　·　只读观察　·　模拟收益并非实际成交',a+sources())
