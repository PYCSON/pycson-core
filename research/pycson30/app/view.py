from io34 import *
from exposure import liquidity,levels_for,strongest
from curve import curve
from scout35 import diagnose,compare,riskplan
def session(data):
    mode=data['mode'];samples=data['samples']
    require(mode in FORM and data['format']==FORM[mode]+'_WATCH','military file needed')
    require(1<=len(samples)<=100,'length')
    result=[];prev=None;seen={};tags={}
    for s in samples:
        require(s['mode']==mode and (not prev or stamp(s['utc'])>=prev),'sequence')
        prev=stamp(s['end'])
        active=parse(s)
        for i,x in active.items():
            require(x.tier==kind36(mode),'unsupported')
            require(seen.setdefault(i,(x.full,x.raw))==(x.full,x.raw),'material changed')
        for n,p in s['books'].items():
            for o in p['orders']+p['unknown_quotes']:
                require(tags.setdefault(o['tag'],n)==n,'order changed')
        result.append((s,active))
    return result
def recovery(hist):
    # One drawdown at a time per unconditional name and rank. Equal or
    # higher reappearance does not show whether an order actually filled.
    watch=[]
    if len(hist)<2:return watch
    for name in sorted(hist[0]['s']['books']):
        for pos in (2,3):
            seq=[]
            for rec in hist:
                s=rec['s'];r=s['books'][name]
                ladder=sorted([o['price']for o in r['orders']+r['unknown_quotes'] if not o['filters']],reverse=True)
                seq.append((stamp(s['end']),ladder[pos-1] if len(ladder)>=pos else 0))
            prev=None;pending=None;closed=[];censored=0
            for t,price in seq:
                if prev and (t-prev[0]).total_seconds()>1800:
                    if pending:censored+=1
                    prev=pending=None
                if pending:
                    if price>=pending[1]:
                        closed.append((t-pending[0]).total_seconds()/60);pending=None
                elif prev and prev[1]>price:pending=(t,prev[1])
                prev=(t,price)
            if pending:censored+=1
            if closed or censored:
                watch.append([escape(name),pos,len(closed),censored,' / '.join(f"{v:.1f}"for v in closed) or '—'])
    return watch
def event(cur,prev,blocked):
    s,active=cur['s'],cur['active']
    cur.update(confirm=None,event='有候选，等待复看' if cur['choice'] else '无抗撤单候选',fresh=None)
    if not prev:return
    last=prev['active']
    cur['fresh']=len(set(active)-set(last))
    p=prev['choice']
    if not p:return
    sec=(stamp(s['end'])-stamp(prev['s']['end'])).total_seconds()
    if not 0<sec<=1800:cur['event']='观察间断，重新计时';return
    ids=p['ids'];matches=sum(i in active for i in ids)
    if matches<10:cur['event']=f'原材料余 {matches}/10，未确认';return
    new=liquidity([active[i]for i in ids],Quotes(s['books'],1,False))
    if new['missing']>0:cur['event']='原配方报价缺失，未确认';return
    if p['peak_fraction']<=.5+1e-12 and new['peak_fraction']>.5+1e-12:
        cur['event']='回款重新集中，未确认';return
    if not candidate(new):cur['event']='原配方未通过复核';return
    if set(ids)&blocked:cur['event']='复现但与已记账的材料重叠';return
    blocked.update(ids)
    new.update(minutes=sec/60,observed=s['end'])
    cur.update(event='连续两轮可见，冻结模拟成本',confirm=new)
def analyse(data,progress=lambda m:None,hist=None):
    parsed=session(data);out=list(hist or []);blocked=set()
    for r in out:
        if r['confirm']:blocked.update(r['confirm']['ids'])
    for j,(s,a) in enumerate(parsed[len(out):],len(out)+1):
        progress(f'第 {j} 轮 · 对比配方和复核消失风险')
        r=dict(s=s,active=a,choice=None)
        event(r,out[-1] if out else None,blocked)
        r.update(choose(s,{i:x for i,x in a.items() if i not in blocked}))
        if out:compare(out[-1],r)
        r['excluded']=len(a)-r['pool']
        if not out or not out[-1]['choice']:r['event']='等待复看' if r['choice'] else '无通过候选'
        out.append(r)
    return out
def html(title,body):
    return """<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'"><title>"""+escape(title)+"""</title><style>
body{background:#f3f6f5;color:#162f39;margin:0;font:16px/1.65 system-ui,'Microsoft YaHei',sans-serif}
main{max-width:1080px;padding:24px;margin:auto}header{border-top:5px solid #2dd4a5;background:#103640;color:white;padding:24px 32px;border-radius:8px}
h1{font-size:clamp(24px,4vw,34px);line-height:1.3;margin:6px 0}small{color:#79dec1;letter-spacing:2px}h2{margin:32px 0 12px;font-size:21px}section,details{margin:12px 0;background:white;border-radius:8px;padding:16px 20px;border:1px solid #d9e4e0}
div{overflow-x:auto}table{width:100%;border-collapse:collapse;white-space:nowrap;font-size:14px;font-variant-numeric:tabular-nums}td,th{padding:10px 12px;text-align:right;border-bottom:1px solid #e0ebe7}td:first-child,th:first-child{text-align:left}th{color:#42616a;background:#e6efec}b{color:#066e57}em{color:#a54827;font-style:normal}summary{cursor:pointer;color:#0a6c61}p{margin:9px 0}tr:hover td{background:#f1f8f5}
</style><main><header><small>PYCSON　/　3.6　　 MARKET LAB</small><h1>"""+escape(title)+'</h1></header>'+body+'</main></html>'
def table(labels,rows):
    return '<div><table><thead><tr>'+''.join('<th>'+k+'</th>'for k in labels)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+str(k)+'</td>'for k in row)+'</tr>'for row in rows)+'</tbody></table></div>'
def cash(x):
    if x is None:return '—'
    t='b' if x>1e-9 else 'em'
    return f'<{t}>{x*100:+.3f}</{t}>'
def value(p,k='ev'):return cash(p.get(k) if p else None)
def when(s):return stamp(s).astimezone(timezone(timedelta(hours=8))).strftime('%m-%d %H:%M:%S')
def delayed_page(first,later_run):
    h=analyse(first);samples=session(later_run)
    require(first['mode']==later_run['mode'],'mode')
    out=[]
    for r in h:
        p=r['confirm']
        if p is None:continue
        s=next((s for s,_ in samples if stamp(s['utc'])-stamp(p['observed'])>=timedelta(hours=168)),None)
        if s is None:out.append([when(p['observed']),'尚未到期',value(p),'—','—']);continue
        reval=calc([r['active'][i]for i in p['ids']],Quotes(s['books'],1,False))
        out.append([when(p['observed']),when(s['utc']),value(p),value(reval),f"{reval['missing']:.1%}"])
    return html('冻结配方的延迟估值','<section>只看前一份文件的连续确认记录。取所选第二份文件中满 168 小时后的首个合格时点，保持原配方与确认时的成本。未出现第二笔的产物暂按零回款施压，保留缺价概率。金额为美分，未模拟实际交易、随机开炉、成交排队或买家资金共享。</section>'+table(['冻结','复看','当时期望','延迟估值','缺价概率'],out)+('' if out else '<section>没有两轮确认的记录可供复看。</section>'))

def candidate(p):
    return bool(p and p['missing']==0 and min(p[k] for k in ('ev','any1','r3','shock25','fee6','combined'))>1e-9)
def choose(s,a):
    book=Quotes(s['books'],1,False);b=s['books']
    ans={'pool':len(a),'top':None,'hedge':None,'choice':None,'switch':None,'status':'不足十件','curve_note':'','unpriced':None}
    ans['study']=diagnose(a,b)
    if len(a)<10:return ans
    sol=solve(list(a.values()),book,guard=500,nodes=22000,regional_limit=4000)
    ans['status']={'OPTIMAL_PRICED':'全价最优','NODE_LIMIT':'未证最优','NO_FEASIBLE_PRICED':'缺全价配方'}.get(sol['status'],'未决')
    if not sol['best']:return ans
    p=liquidity([a[x['asset']]for x in sol['best']['inputs']],book)
    ans['top']=p
    opts=[p]
    if p['ev']>0:
        q,sets=levels_for(a,b)
        z=strongest(q,sets,2500,65)
        ans['hedge']=z
        if z['plan']:opts.append(z['plan'])
        opts=[x for x in opts if candidate(x)]
        if opts:ans['choice']=max(opts,key=lambda x:x['combined'])
    if ans['study']['choice']:ans['choice']=ans['study']['choice']
    if ans['choice']:riskplan(ans['choice'])
    # Recalculate price switches using the current material set. Avoid
    # claiming linearity when different outcomes qualify for different bids.
    key='Tec-9 | VariCamo (Factory New)'
    if key in b and p['ev']>0:
        orders=book[key]
        if len(orders)<2 or any(x['filters'] for x in orders):
            ans['curve_note']='关键产物不足两笔或有附加条件，未画切换线。'
        elif orders[1]['price']>100000:
            ans['curve_note']='点价区间过大，跳过。'
        else:
            try:
                ans['switch']=curve(a,b)
            except ValueError:
                ans['curve_note']='切换线未求完，已保留观察值。'
    return ans

def hurdle(z,goal):
    for v in z['segments']:
        if v['right']+1e-12<goal:continue
        if v['left']>=goal-1e-12:return v['low']
        step=(v['right']-v['left'])/(v['high']-v['low'])
        return v['low']+math.ceil((goal-v['left'])/step-1e-9)
    return None
def show(p):
    return escape(p['label'])+f"　成本 ${p['cost']:.4f}　第二笔 {value(p)}　组合压力 {value(p,'combined')}　单炉盈利概率 {p['win']:.1%}"
def page(hist):
    f=sum(bool(r['confirm'])for r in hist)
    h=f'<section><b>{len(hist)} 轮　·　{f} 条不重复模拟记录</b><p>金额按美分，标 $ 的数值按美元。全价最优仅覆盖各可能产物都有两笔合格订单的方案。确认过的材料从本次文件后续搜索中移除。没有实际成交。</p></section>'
    h+=table(['北京时间','可用池','已占用','第二笔','第三笔缺档计零','最大贡献减 25%','组合压力','上轮信号'],[[when(r['s']['end']),r['pool'],r['excluded'],*[value(r['top'],k) for k in ('ev','r3','shock25','combined')],r['event']]for r in hist])
    h+='<section>按系列配比和磨损区间分别搜索，优先选压力后仍正且单项占比不超过 50% 的候选，其余合格配方另作观察。组合压力含最大产物降价与费用变化。基准材料上浮 3%，回款乘 0.936341。第三笔压力将没有第三笔的产物按零处理。组合压力同时把卖费调到 6% 并把最大贡献产物的第二笔降低 25%。上述测试与额外撤一笔都过零才列为候选。需在 30 分钟内用同十件再次通过，按确认成本冻结。两轮间是否在售未知。筛选规则是研究预设，未证明长期有效。</section>'
    for j,r in enumerate(hist,1):
        s=r['s'];unknown=sum(len(v['unknown_quotes'])for v in s['books'].values())
        h+=f'<details open><summary>第 {j} 轮　{r["status"]}　{unknown} 笔买家不可辨识</summary>'
        if r['confirm']:h+='<p><b>本轮已冻结</b>　'+show(r['confirm'])+f"　最大单项 {r['confirm']['peak_fraction']:.1%}</p>"
        h+=details35(r)
        p=r['top']
        if not p:h+='</details>';continue
        h+='<p>第二笔最优　'+show(p)+'</p>'
        if r['hedge']:
            z=r['hedge'];note='最优值已核对' if z['upper']<=z['value']+1e-9 else '有未排除的上界'
            h+=f'<p>抗跌 25% 重配　{note}　{cash(z["value"])} 至 {cash(z["upper"])}（允许跳过）</p>'
        if r['choice']:
            kind='观察 · 余量薄或依赖集中' if r['choice']['safe']<.01 or r['choice']['peak_fraction']>.5 else '重点复看 · 各压力均达 1 美分且单项不超过一半'
            h+='<p><b>'+kind+'</b>　'+show(r['choice'])+'</p>'
        else:h+='<p><em>未筛到可连续复看的配方。</em></p>'
        p=r['choice'] or p
        h+=f"<p>以下是{'待复看' if r['choice'] else '第二笔最优'}配方。关键产物 {escape(p['primary'])} 占预计回款 {p['peak_fraction']:.1%}，第三笔缺档概率 {p['gap3']:.1%}。</p>"
        h+=table(['关键产物归零','所有 Tec-9 归零','额外撤一笔','卖费 6%','组合压力','磨损余量'],[[*[value(p,k)for k in ('zero1','tec0','any1','fee6','combined')],f"{p['margin']:.6f}"]])
        if r['switch']:
            z=r['switch'];line=z['threshold']
            h+='<p><b>Tec-9 | VariCamo (Factory New) 价格切换</b>　第二笔首次转正 '+(f'${line/1000:.3f}' if line is not None else '未见')+'。只改变这一产物的估价，其他报价和材料不变。此线未叠加组合压力。</p>'
            for g in (1,2):
                edge=hurdle(z,g/100)
                h+=f'<p>基准期望达到 {g} 美分所需的关键估值　'+(f'${edge/1000:.3f}' if edge is not None else '当前区间内没有达到')+'</p>'
            h+=table(['估值范围 $','基准最优系列配比','左端期望','右端期望'],[[f"{v['low']/1000:.3f} – {v['high']/1000:.3f}",escape(v['label']),cash(v['left']),cash(v['right'])] for v in z['segments']])
        if r['curve_note']:h+='<p>'+r['curve_note']+'</p>'
        h+=table(['材料','本地编号','磨损','原价 $'],[[escape(r['active'][i].full),i,r['active'][i].raw,f"{r['active'][i].price/1000:.3f}"]for i in p['ids']])
        h+=table(['产物','概率','首笔 $','第二笔 $','第三笔 $'],[[escape(v['n']),f"{v['p']:.2%}",*[f'{x/1000:.3f}' if x else '—' for x in (v['q']+[0]*3)[:3]]]for v in p['out']])+'</details>'
    e=recovery(hist)
    h+='<h2>回落后首次再见原价</h2><p>无附加条件的第二、第三笔，间隔大于 30 分钟按中断。未结束单列，不能等同成交后恢复时间。</p>'
    h+=table(['名称','第几笔','恢复次数','未完','观察分钟'],e) if e else '<p>尚无可统计事件。</p>'
    return html('跨系列捡漏与独立配料',h)

def details35(r):
    d=r['study'];s=d['method'];c=d['capacity']
    msg='已覆盖本轮报价齐全的正值区间' if d['meta']['finished'] else '搜索预算用尽，配比数为下限'
    h=f"<p>{msg}。基准正值 <b>{d['n']}</b> 种，压力后仍正 <b>{d['n2']}</b> 种，其中最大回款占比不超过 50% 的有 <b>{d['n3']}</b> 种。</p>"
    if not d['stress']['finished']:h+='<p><em>压力搜索未穷尽，缺少结果不能断言无解。</em></p>'
    if c:
        h+=f"<p>含相同配比的两炉配对共 {c['n']} 组。"
        h+=('成本与磨损界限已排除全部配对。当前最多一炉满足压力要求。' if not c['open'] else f"仍有 {len(c['open'])} 组未排除，尚未证实可独立配料。")+'</p>'
    elif d['n2']:h+='<p>未执行双炉上界测试，不能把多个配方视作多炉。</p>'
    if 'drop' in r:
        h+=f"<p>较上轮多见 {r['won']} 件，消失 {r['lost']} 件，同编号降价 {r['drop']} 件。重新出现也计入多见。</p>"
        if r.get('rescued'):h+='<p><b>上轮守候价被触发</b>　'+show(r['rescued'])+'。仅为一次重算，不计入已确认。</p>'
    if not s['base']:return h
    lines=[]
    for key,k in [('base','最高基准'),('half','单项 ≤50%'),('balanced','单项 ≤50% · 压力优先'),('third','单项 ≤35%'),('least','最分散'),('naked','无 Tec-9 产物'),('safe','压力优先')]:
        p=s[key]
        if not p:continue
        lines.append([k,escape(p['label']),f"{p['peak_fraction']:.2%}",value(p),value(p,'safe'),value(p,'tec0'),f"{p['win']:.2%}"])
    h+=table(['对照','配比','最大回款占比','第二笔','压力最低值','Tec-9 归零','盈利概率'],lines)
    h+='<p>压力最低值取全部退至第三笔、额外撤一笔、最大产物降价 25% 同时收 6% 卖费三者中的最低净期望。缺第三笔按零。各行可能用到相同材料。</p>'
    if d['alerts']:
        u=s['balanced'];h+='<details><summary>单项 ≤50% 压力优先 · 等待同系列材料补位</summary><p>'+escape(u['label'])+'。每行只替换一件，固定其他九件、报价与磨损区间。价格为模型上限，真实挂牌须重新核算。归一化磨损可跨皮肤，下列原始磨损仅适用于该行相同皮肤。</p>'
        def fee(x):return f'${x/1000:.3f}'if x>0 else '单件不足'
        h+=table(['原件','当前','压力转正上限','余 1 美分上限','归一化磨损','同皮肤原始磨损'],[[escape(v['n']),fee(v['price']),fee(v['max']),fee(v['goal']),f"{v['lo']/1e6:.6f} – {v['hi']/1e6:.6f}",f"{v['rawlo']/1e6:.6f} – {v['rawhi']/1e6:.6f}"] for v in d['alerts']])+'</details>'
    return h
