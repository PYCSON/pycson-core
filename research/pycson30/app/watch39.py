"""PYCSON 3.9. Capped cross-collection search and read-only, atomic sampling."""
from run38 import *
from heapq import nsmallest
LIVE=(ROOT/'seed39.gz').is_file() and not (ROOT/'OFFLINE_ONLY').exists()
KITS=load(ROOT/'seed39.gz') if LIVE else read(ROOT/'seed39.json')
for mode,cfg in KITS.items():
    CONFIG[mode]=cfg
    FORM[mode]='PYCSON39'

class Slow(collector.Pace):
    def call(self,key,stage,params=None,ids=None,lookup=None):
        self.check()
        self.pause(max(0,self.ready-time.monotonic()))
        self.notify(stage);self.count+=1
        try:
            return collector.request_once(key,params,ids,lookup)
        except collector.Limited as e:
            raise collector.Limited(e.seconds,stage) from None
        finally:
            self.ready=time.monotonic()+(15 if lookup is not None else 4)

def wheel(conf,j,limit,priority=()):
    # Keep one rotating exploration slot even at the lowest request budget.
    names=conf['search'];n=len(names);width=max(1,limit//2)
    chosen=[names[(j*width+k)%n]for k in range(width)]
    hot=conf['hot']
    cyclic=hot[j%len(hot):]+hot[:j%len(hot)]
    return list(dict.fromkeys(chosen+list(priority)[:1]+cyclic+names))[:limit]

def collect39(key,m,cache,labels,tags,notify,stop,j=0,prev=None):
    if not LIVE:raise collector.Problem('OFFLINE_FIXTURE')
    c=KITS[m];protect=set();last=[]
    if prev:
        ids=set(prev['nom']) | set((prev['pick']or {}).get('d',{}))
        protect={i for i,r in labels.items() if r in ids}
        last=[prev['active'][i].full for i in sorted(ids)]
    requests=0;waited=0
    for retry in range(6):
        pace=Slow(notify,stop)
        start=collector.now().isoformat()
        look=wheel(c,j,max(1,4>>retry),last)
        # Never carry an incomplete book or a tentative identity into a later attempt.
        lab=labels.copy();alias=tags.copy()
        try:
            try:added,skips=discover(key,{**c,'search':look},cache,notify,stop,pace)
            except collector.Problem as e:
                if str(e)!='DISCOVERY':raise
                added={};skips=None
            keep=trim({**cache,**added},c,protect|set(added),limit=1400)
            rows={**keep,**c['d']}
            s=collector.acquire(key,rows,c['books'],notify,stop,alias,pace)
        except collector.Limited as e:
            requests+=pace.count
            delay=max(min(3600,300*2**retry),e.seconds+2)
            if retry==5 or delay>7200:raise collector.Limited(delay,e.stage) from None
            waited+=delay
            pace.pause(delay,f'{e.stage} · HTTP 429，待重新采集本轮 {retry+1}/5')
            continue
        def ref(i):return lab.setdefault(i,str(len(lab)+1))
        s['frame']['d']={ref(i):v[:3]for i,v in sorted(s['frame']['d'].items())}
        s.update(mode=m,format=FORM[m],fixed={'cash':[ref(i)for i in c['ref']['cash']]},
            discovery=dict(start=start,valid=len(added),ignored=skips,watch=len(rows),
                new=sum(i not in cache and i not in c['d'] for i in added),names=len(look),
                possible=len(c['search']),retries429=retry,waited=waited,requests=requests+pace.count))
        parse(s)
        for oldmap,newmap in ((cache,keep),(labels,lab),(tags,alias)):
            oldmap.clear();oldmap.update(newmap)
        return s

def price39(a,ids,q):
    if not ids or not set(ids)<=a.keys() or max(Counter(a[i].col for i in ids).values())>6:return
    if not all(safe(a[i],'away')for i in ids):return
    v=guardplan(a,ids,q)
    if not v or not v['gate']:return
    v['thirdStress']=None
    if v['third'] is not None:
        v['thirdStress']=val(sum(o['p']*o['q'][2]/1000 for o in v['out']),v['ask'],200)
    v['loss']=sum(o['p']for o in v['out'] if val(o['q'][1]/1000,v['ask'],200)<0)
    v['ceiling']=threshold(round(v['gross']*1800000),0)/1000
    return v

def strong(v):
    return bool(v and v['extra']>=1 and v['peak']<=.45 and v['thirdStress'] is not None and v['thirdStress']>=0)

def search39(a,q,anchor):
    # Fast shortlist for the Windows client. The separate C++ bound is for public panels only.
    if len(a)<10:return None,[],0
    rows=defaultdict(list)
    for i,x in a.items():rows[x.col].append((x.price,float(x.w),i))
    x=next(iter(a.values()));memo={};picks={};seen=set()
    def test(ids):
        k=tuple(sorted(ids))
        if k in seen:return
        seen.add(k)
        if v:=price39(a,ids,q):picks[k]=v
    test(anchor)
    def options(c,m):
        if (c,m) not in memo:
            memo[c,m]=nsmallest(6,((p*float(A)+m*w,w,i)for p,w,i in rows[c]))
        return memo[c,m]
    for lo,hi,v in windows(x.tier,x.st,q,set(rows)):
        rates={c:g*float(R)*.98/1800 for c,(g,f) in v.items()if f*9506*98>=12000*10000*100}
        if len(rates)<2:continue
        def probe(m):
            t=nsmallest(10,((p-rates[c],w,i)for c in rates for p,w,i in options(c,m)))
            if len(t)!=10:return None
            wear=sum(z[1] for z in t)
            if float(lo)-1e-10<=wear<=float(hi)+1e-10:test([z[2]for z in t])
            return wear
        w=probe(0)
        if w is None or float(lo)<w<float(hi):continue
        sign=1 if w>=float(hi) else -1
        target=float(hi if sign>0 else lo)
        low,high=0,128
        while sign*(probe(sign*high)-target)>0 and high<2097152:
            low=high;high*=4
        for _ in range(9):
            mid=(low+high)/2
            if sign*(probe(sign*mid)-target)>0:low=mid
            else:high=mid
    winner=max(picks.values(),key=lambda r:r['extra'],default=None)
    qualified=max((v for v in picks.values() if strong(v)),key=lambda r:r['extra'],default=None)
    return winner,list(qualified['d'])if qualified else [],len(picks)

def review39(data,progress=lambda s:None,hist=None):
    m=data['mode']
    require((m in KITS or m in SEED) and data['format']==FORM[m]+'_WATCH','mode')
    out=list(hist or [])
    if out:require(len(out)+1==len(data['samples'])and out[-1]['s'] is data['samples'][-2],'sequence')
    seq=session(data)
    used=set();held=Counter();seen=set()
    for z in out:
        seen.update(z['active']);used.update(z['filled']);held.update(z['tags'])
    for s,active in seq[len(out):]:
        progress('第 %d 轮 · 重配十件与复查上一轮提名'%(len(out)+1))
        a={i:x for i,x in active.items()if safe(x,'away') and i not in used}
        prev=out[-1]if out else None
        ok=bool(prev and 0<(stamp(s['end'])-stamp(prev['s']['end'])).total_seconds()<=1800)
        new={i for i in a if i not in seen}if prev else set()
        cuts={i for i,x in a.items()if ok and i in prev['active']and x.price<prev['active'][i].price}
        seen.update(active)
        q=Quotes(available(s['books'],held),1,False);filled=[];tags=[]
        v=price39(a,prev['nom'],q) if ok else None
        if strong(v):
            filled=list(v['d']);tags=reserve(filled,a,q);held.update(tags);used.update(filled)
            for i in filled:del a[i]
            q=Quotes(available(s['books'],held),1,False)
        pick,nom,count=search39(a,q,s['fixed']['cash'])
        out.append(dict(s=s,active=active,nom=nom,filled=filled,tags=tags,confirm=v if filled else None,
            new=len(new),cuts=len(cuts),changed=len(set((pick or {}).get('d',{}))&(new|cuts)),
            pick=pick,kept=len(a),ok=ok,count=count))
    return out

def page39(hist):
    z=hist[-1];d=z['s']
    a=cards([('有效轮数',len(hist)),('独立提名轮数',sum(bool(t['nom'])for t in hist)),
        ('次轮仍成立',sum(bool(t['filled'])for t in hist)),('本轮可用材料',z['kept'])])
    a+='<section>全程排除 Arabesque 和含 Tec-9 产物的系列。单系列最多 6 件，按第二笔匹配买单扣全成本再降 2%，所有产物卖后余额须达 $12。表中展示每轮找到的最高压力净期望。提名另要求净期望至少 $1、第三笔压力净期望非负、最大单款贡献不超过 45%。下轮 30 分钟内同十件复核通过，才占用材料和各可能产物的一份第二笔买单。匿名订单可能属于同一买家。仅模拟。</section>'
    rows=[]
    for j,r in enumerate(hist):
        p=r['pick']or {};m=r['s'].get('discovery',{})
        rows.append([j+1,escape(str(r['s']['end'])[:19]),r['kept'],r['new'],r['cuts'],r['count'],r['changed'],money(p.get('extra')),money(p.get('thirdStress')),'是'if r['nom']else'—',money((r['confirm']or {}).get('extra')),int(m.get('retries429',0))])
    a+='<h2>每轮重配</h2>'+table(['轮','结束 UTC','可用','初见','降价','复算通过','入选变动件','第二笔压力','第三笔压力','提名','上轮确认净值','429 等待次数'],rows)
    if p:=z['pick']:
        a+='<h2>'+escape(p['label'])+'</h2><section>十件 $%.3f，达到 $1 所需总价上限 $%.3f。单炉模型亏损概率 %.1f%%，最大单款贡献 %.1f%%。</section>'%(p['ask'],p['ceiling'],100*p['loss'],100*p['peak'])
        a+=table(['材料','磨损','挂牌 $'],[[escape(n),escape(w),f'{p/1000:.3f}']for p,n,w in p['d'].values()])
        a+=table(['产物','概率','第二笔 $','第三笔 $'],[[escape(o['n']),f"{100*o['p']:.2f}%",o['q'][1]/1000,o['q'][2]/1000 if len(o['q'])>2 else '—']for o in p['out']])
    else:a+='<section>本轮未检出满足配比、磨损、买单深度及最低提现要求的候选。空白项不代表零利润。</section>'
    a+='<section>动态搜索使用磨损分区与有限斜率，可能漏解。仅覆盖已采样的系列、材料和买单。初见指本次运行首次看到，不能证明刚刚上架。压力净值按材料加价 3%、入金 3.9% 加 $0.35、卖费 2%、回款折让 3%、提现 1.5% 加 $1、换汇 1%、年率 5% 占用 14 天估算。未计税、撤回与履约损失。</section>'
    return page37('独立路线的跨轮核验',escape(d['mode'])+' · 逐件去重 · 只读观察 · 美元',a+sources()).replace('3.7　　 研究记录','3.9　　 混搭核验')
