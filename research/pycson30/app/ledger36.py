"""Opportunity counts from a single ordered file. Two separate hypothetical ledgers."""
from trigger36 import *
from view import session,html,table,cash,when,recovery
from io34 import *

def available(books,held):
    if not held:return books
    def avail(o):return o['remaining']-held.get(o['tag'],0)
    return {n:{k:[dict(o,remaining=avail(o))for o in u[k]if avail(o)>0] for k in ['orders','unknown_quotes']}for n,u in books.items()}

def reserve(ids,a,q):
    # Guard all possible outcomes. No assertion that all of them would be sold.
    xs=[a[i]for i in ids];w=sum(x.w for x in xs)/10
    return [q.fits(n,v)[1]['tag']for c in sorted({x.col for x in xs})for n,v in outputs(xs[0].tier,c,xs[0].st,w)]

def independent(x):return not any(isT(n)for n,l,h in O[x.tier,x.col])
def gate(p):return qualifies(p) and p['clean']
def gap(cur,prev):
    if not prev:return 0
    v=(stamp(cur['end'])-stamp(prev['end'])).total_seconds()
    return v if 0<v<=1800 else 0

def recap(p,a,q,strict):
    if not p:return None,'无待确认'
    if not set(p['ids'])<=a.keys():return None,'有材料消失'
    x=mark(p['ids'],a,q)
    if not x:return None,'报价不足'
    if (gate(x) if strict else x['clean']and x['ev']>1e-9):return x,'复核通过'
    return None,'重算未达标'

def timebox(hist):
    seconds=sum(u['dt'] for u in hist)
    t0=stamp(hist[0]['s']['end'])
    windows=[]
    for j in range(1,len(hist)):
        if not hist[j]['dt']:t0=stamp(hist[j]['s']['end']);continue
        if stamp(hist[j]['s']['end'])-t0>=timedelta(days=1):
            day=[r for r in hist[:j+1] if t0<stamp(r['s']['end'])<=t0+timedelta(days=1)]
            windows.append(dict(start=t0.isoformat(),strict=sum(bool(r['confirm'])for r in day),loose=sum(bool(r['weak'])for r in day),partial=sum(not r['done']for r in day)))
            t0+=timedelta(days=1)
    return seconds,windows

def analyse(data,progress=lambda m:None,hist=None):
    out=list(hist or []);used=set();shadow=set();held=Counter();seen=set()
    if out:
        require(len(data['samples'])==len(out)+1 and out[-1]['s'] is data['samples'][-2],'append')
        parsed=session({**data,'samples':data['samples'][-2:]})[-1:]
    else:parsed=session(data)
    for r in out:
        if r['confirm']:used.update(r['confirm']['ids']);held.update(r['reserved'])
        if r['weak']:shadow.update(r['weak']['ids'])
        seen.update(r['active'])
    for j,(s,a) in enumerate(parsed,len(out)+1):
        progress(f'第 {j} 轮 · 复核材料与买单占用')
        prev=out[-1] if out else None
        dt=gap(s,prev['s']if prev else None)
        fresh=transitions(prev['active'],a,seen) if dt else {}
        b=available(s['books'],held);q=Quotes(b,1,False)
        conf,reason=recap(prev['choice'] if dt else None,a,q,True)
        weak,_=recap(prev['base'] if dt else None,a,Quotes(s['books'],1,False),False)
        tags=[]
        if conf:
            require(not used.intersection(conf['ids']),'overlap')
            tags=reserve(conf['ids'],a,q);held.update(tags);used.update(conf['ids'])
            b=available(s['books'],held);q=Quotes(b,1,False)
        if weak:
            require(not shadow.intersection(weak['ids']),'base overlap')
            shadow.update(weak['ids'])
        basepool=[x for i,x in a.items() if i not in shadow and independent(x)]
        base,cert=single(basepool,Quotes(s['books'],1,False),nodes=4500,positive=True)
        base=mark(base['ids'],a,Quotes(s['books'],1,False)) if base and base['ev']>1e-9 else None
        active={i:x for i,x in a.items()if i not in used}
        r=dict(s=s,active=a,dt=dt,events=Counter(fresh.values()),reserved=tags,confirm=conf,weak=weak,base=base,
               reason=reason if dt else ('起始轮' if not prev else '间隔过长'),choice=None,cert=cert,alerts=[],hits=[],watch=[],meters=[])
        progress(f'第 {j} 轮 · 匹配上一轮反推条件，整炉重配')
        picks={};full=True
        if dt:
            for ps in prev['alerts']:
                matched,measure=scan(ps,active,b,fresh,seconds=5)
                full &= measure['complete']
                r['hits'].append(measure)
                for p in matched:picks[tuple(sorted(p['ids']))]=p
        if prev:prev['alerts']=[]
        current,meta=surface(active,b,stress=True,budget=32000,limit_time=time.monotonic()+12)
        for v in current:
            if v['safe']>1e-9:
                key=tuple(sorted(v['ids']))
                if key not in picks:picks[key]=mark(v['ids'],active,q)
        eligible=[p for p in picks.values()if gate(p)]
        leaders=sorted(eligible,key=lambda p:(-p['safe'],p['peak_fraction'],p['ids']))
        r.update(choice=leaders[0]if leaders else None,total=len(picks),profiles=len(set(p['label'] for p in eligible)),
                 done=meta['finished'],checked=full,strict=len(eligible),branches=meta,held=sum(held.values()),used=len(used))
        for k in [1,2]:
            progress(f'第 {j} 轮 · 反推 {k} 件补位条件')
            ps,m=inverse(active,b,k,only_clean=True,seconds=9,max_cases=60000,budget=18000,share=50,goal=10)
            r['meters'].append(m);r['alerts'].append(ps)
            # Limit display by requested slots, not by raw duplicates.
            seen_g=set()
            for p in sorted(ps,key=lambda p:(-p['goal'],p['share'],p['label'])):
                g=tuple(p['open'])
                if g in seen_g:continue
                seen_g.add(g);r['watch'].append(p)
                if len(seen_g)>=6:break
        r['nforecast']=[len(t)for t in r['alerts']]
        out.append(r);seen.update(a)
    return out

def page(h):
    seconds,days=timebox(h)
    count=sum(bool(r['confirm']) for r in h)
    n=sum(bool(r['weak'])for r in h)
    status=' · '.join(f"{when(w['start'])} 起 24 小时，严格 {w['strict']}，宽松 {w['loose']}，未搜完 {w['partial']} 轮"for w in days)
    body=f"""<section><b>严格确认 {count} 次　·　宽松对照 {n} 次　·　{len(h)} 轮</b>
    <p>可连接的采样间隔合计 {seconds/60:.1f} 分钟。{status or '没有连续覆盖 24 小时的采样序列，暂不推算每天次数。'}</p>
    <p>两组都排除全部 Tec-9 产物。各自每轮最多选一组，下一轮在 30 分钟内重算同十件，确认后不再用同一材料编号。两组不能相加。金额为美元，时间为北京时间。</p>
    <p>宽松组只看第二笔期望为正。严格组取全部退至第三笔、额外撤走一笔、最大贡献产物降价 25% 且卖费模型调到 6% 三者最低值，要求至少 $0.010，最大回款贡献不超过 50%。每确认一炉，后续为每个可能产物的第二笔订单各扣一个额度。严格组是保守模拟，名单会受采样频率和搜索上限影响。</p></section>"""
    rows=[];plans=[]
    for i,r in enumerate(h,1):
        s=r['s'];e=r['events'];z=r['nforecast']
        mark1='✓' if r['done'] else '部分'
        mark2='✓' if r['checked'] and all(m['complete']for m in r['meters'])else '部分'
        rows.append([when(s['end']),len(r['active']),f"{e['new']} / {e['back']} / {e['cut']}"if r['dt']else '—',
            str(z[0])+' / '+str(z[1]),sum(m['clear']for m in r['hits']),r['total'],r['profiles'],r['reason'],mark1+' / '+mark2])
        for k,name in [('base','宽松提名'),('weak','宽松复现'),('choice','严格提名'),('confirm','严格复现')]:
            u=r[k]
            if u:plans.append([i,name,escape(u['label']),f"${u['cost']:.4f}",f"{u['ev']:+.4f}",f"{u['r3']:+.4f}",f"{u['safe']:+.4f}",f"{u['peak_fraction']:.1%}"])
    body+='<h2>逐轮观察</h2>'+table(['完成时间','材料','初见 / 回归 / 降价','单 / 双补位条件','触发通过','压力候选','严格配比','严格复看','重配 / 反推'],rows)
    body+='<section>初见指本文件首次看到，可能是旧挂牌进入搜索范围。触发通过按单、双通道分别统计，可能重叠。压力候选包含依赖 Tec-9 或利润不足一美分的配方。两栏标为部分时，仅代表已检查范围。宽松搜索达到节点上限的轮数为 '+str(sum('LIMIT'in str(r['cert'])for r in h))+'。</section>'
    body+='<h2>不含 Tec-9 的提名与确认</h2>'+ (table(['轮次','类别','配比','成本','第二笔','第三笔','压力最低','最高贡献'],plans)if plans else '<section>本次未筛到满足门槛的提名。</section>')
    body+='<h2>最后一轮的反向补位条件</h2><section>每种补位系列最多显示一条预算最高的条件，每类最多六种。只针对本轮保留的其余材料，磨损已按各皮肤取值范围归一化。双件按价格合计、磨损之和判断。边界需重算。</section>'
    tail=h[-1];rows=[]
    for p in tail['watch']:
        rows.append([' + '.join(escape(small(c))for c in p['open']),f"${p['goal']/1000:.3f}",f"{float(F(p['low'])):.6f} – {float(F(p['high'])):.6f}",escape(p['label']),f"{p['share']:.1%}"])
    body+=table(['待补系列','总价上限','归一磨损之和','完整配比','最高贡献'],rows) if rows else '<section>当前未找到严格补位条件。</section>'
    for p in tail['watch']:
        body+='<details><summary>保留材料 · '+escape(p['label'])+'</summary>'+table(['本次编号','材料','价格','原磨损'],[[i,escape(x.full),f"${x.price/1000:.3f}",escape(x.raw)]for i in p['lock']for x in [tail['active'][i]]])+'</details>'
    moves=recovery(h)
    if moves:body+='<details><summary>不限磨损的买单回升 · 间隔超过 30 分钟按中断</summary>'+table(['品种','笔次','回升','未观测到回升','观察历时（分）'],moves)+'</details>'
    body+='<section>模型沿用材料成本乘 1.03、第二笔毛回款乘 0.936341 的实验折算。缺第三笔按零处理。订单记录可能属于同一买家。未校验真实成交、资金占用、交付及最终售价。</section>'
    return html('反向补料与机会计数',body)

def delayed_page(first,later_run):
    require(first['mode']==later_run['mode'],'mode')
    h=analyse(first);later=session(later_run);rows=[]
    for r in h:
        if not (p:=r['confirm']):continue
        s=next((s for s,a in later if stamp(s['utc'])-stamp(r['s']['end'])>=timedelta(hours=168)),None)
        if not s:rows.append([when(r['s']['end']),'未满 168 小时','—','—']);continue
        u=calc([r['active'][i] for i in p['ids']],Quotes(s['books'],1,False))
        rows.append([when(r['s']['end']),when(s['utc']),f"{u['ev']:+.4f}",f"{u['missing']:.1%}"])
    return html('严格确认后的延迟估值','<section>美元。固定确认时材料和成本，用满 168 小时后的第一组买单重估。缺第二笔按零回款估计。</section>'+table(['确认时间','复查时间','第二笔期望','缺价概率'],rows)+('' if rows else '<section>没有严格确认记录。</section>'))
