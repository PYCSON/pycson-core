"""Offline only. Strictly within one anonymous observation session."""
from independent311 import *
from datetime import timedelta
def freeze(plan,tape,schedule):
    # Select the three most expensive IDs first, without using later availability.
    first=tape[0][1];ids=sorted(plan['d'],key=lambda i:(-first[i].price,i))
    assert len(ids)==len(set(ids))==len(schedule)==10
    end=tape[-1][0];cost=0.;a={};last=stamp(end['end'])
    for i,k in zip(ids,schedule):
        s,book=tape[k]
        if i not in book:continue
        x=book[i];days=(last-stamp(s['end'])).total_seconds()/86400
        cost+=(x.price*.00103*1.039+(.35 if not a else 0))*days*.05/365
        a[i]=x
    p=fees310(price39(a,ids,Quotes(end['books'],1,False)))if len(a)==10 else None
    return dict(count=len(a),held=sum(x.price for x in a.values())/1000,interest=cost,
                net=p['extra']-cost if p else None,
                third=p['thirdStress']-cost if p and p['thirdStress'] is not None else None)
def inspect312(data,progress=lambda _:None):
    tape=session(data);hist=inspect311(data,progress)
    windows=[]
    for j in range(2,len(hist)):
        if not hist[j]['comparable'] or not hist[j-1]['comparable']:continue
        for cap in (0,6):
            plan=hist[j-2]['caps'][cap]['best']
            if not plan:continue
            k=tape[j-2:j+1]
            windows.append(dict(start=j-1,cap=cap,bar=strong(plan),prices={tag:freeze(plan,k,schedule)for tag,schedule in (
                ('早购',[0]*10),('分三批',[0]*3+[1]*3+[2]*4),('分两批',[0]*6+[2]*4),('晚购',[2]*10))}))
    return hist,windows
def crossbook(s,profile):
    q=Quotes(s['books'],1,False)
    bids=[q.fits(n,F(str(w))*100)for n,p,ceiling,w in profile['outcomes']]
    def valat(j):
        if not all(len(z)>j for z in bids):return None
        levels=[min(z[j]['price'],v[2])for z,v in zip(bids,profile['outcomes'])]
        if min(levels)*9506*98<12000*10000*100:return None
        gross=sum(t*v[1]/1000 for t,v in zip(levels,profile['outcomes']))
        return gross*float(R)*.98-profile['allin']
    return [sum(len(z)>j for z in bids)for j in (1,2)],[valat(j)for j in (1,2)]
def local312(result):
    hist,windows=result;mode=hist[0]['s']['mode']
    body=cards([('有效轮次',len(hist)),('连续三轮窗口',len({v['start']for v in windows})),('起点过线方案',sum(v['bar']for v in windows)),('实际成交',0)])
    body+='<section>各窗口用起点选出的同十件，按当时单价从高到低锁定先后顺序。分三批取 3、3、4 件，分两批取 6、0、4 件。每次只看当轮挂牌，已选材料视为持有。按终点第二、第三笔匹配买单重估，早购加计资金占用。每个平台预存一次。缺失材料仅列已选成本，不虚构清仓价。表中金额均为美元。</section>'
    if windows:
        rows=[]
        for win in windows:
            for tag,d in win['prices'].items():
                a=win['start'];rows.append([f'{a}–{a+2}',win['cap'],'达标'if win['bar']else'仅诊断',tag,d['count'],f"{d['held']:.3f}",f"{d['interest']:.5f}",money(d['net']),money(d['third'])])
        body+='<h2>跨轮库存模拟</h2><section>起点沿用 3.11 的两个 Prisma 2 上限，统一排除 Arabesque 和会产出 Tec-9 的系列。起点过线要求第二笔至少 $1、第三笔不亏、最大单款回款贡献不超过 45%。重叠窗口或重复材料不能累加成交易次数。'+table(['轮次','Prisma 2 上限','起点','时机','件数','已选挂牌','额外占资','第二笔','第三笔'],rows)+'</section>'
    else:body+='<section>没有可比的三轮组合。至少需要三轮连续记录、相邻间隔不超过 30 分钟，且起点有可估值配方。</section>'
    body+='<h2>普通保密跨平台案例与本地买单的交叉检查</h2><section>'
    if mode=='MixST':
        body+='当前为 StatTrak™。它可以验证独立路线，不能验证普通 Falak 产物的买单。'
    else:
        rows=[]
        for mark,p in read(ROOT/'profiles312.json').items():
            for i,h in enumerate(hist,1):
                depth,values=crossbook(h['s'],p);n=len(p['outcomes'])
                rows.append([mark,i,f'{depth[0]}/{n}',f'{depth[1]}/{n}',money(values[0]),money(values[1])])
        body+='固定研究案例的成本、产物磨损和当时报价上限。只有每种产物均有对应深度、且过最低回款门槛才计算。材料与本地买单不同步，不能视为当时可成交。'+table(['研究案例','轮次','第二笔覆盖','第三笔覆盖','第二笔','第三笔'],rows)
    body+='</section><h2>原独立路线复核</h2>'
    old=local311(hist)
    return old.replace('</header>','</header>'+body).replace('3.11　　 独立路线','3.12　　 采购时机').replace('减少 Prisma 2 依赖','库存积累与独立路线')
