"""Same-file ledgers. No sharing of material or order IDs across files."""
from discover37 import *
from dash37 import *
import ledger36 as prior
F0=Fees(slip=.03)
def again(v,a,q):
    if not v or not set(v['ids'])<=a.keys():return None
    return econ([a[i] for i in v['ids']],q)
def daywindows(h):
    since=stamp(h[0]['s']['end']);out=[]
    for j,v in enumerate(h[1:],1):
        t=stamp(v['s']['end'])
        if not v['dt']:since=t;continue
        if t-since>=timedelta(hours=24):
            u=[x for x in h[:j+1]if since<stamp(x['s']['end'])<=since+timedelta(hours=24)]
            out.append([when(since.isoformat()),len(u),sum(bool(x['confirm']) for x in u),sum(bool(x['closed']) for x in u),sum(x['partial']for x in u)])
            since+=timedelta(hours=24)
    return out
def fill(ref,a,b):
    if len(ref)!=10 or len(set(ref)&set(a)) not in (8,9):return None
    pool={i:replace(x,locked=i in ref) for i,x in a.items() if independent(x)}
    ans=optimize(pool,b,'bank',nodes=8000)
    if v:=ans['plan']:
        v['newids']=[i for i in v['ids'] if i not in ref]
        v['cap']=sum(a[i].price/1000 for i in v['newids'])+v['ev']['bank']/1.07017-1.35/1.07017
    return ans
def analyse(data,progress=lambda v:None,hist=None):
    out=list(hist or []);used=set();reserved=Counter();seen=set()
    if out:
        require(len(data['samples'])==len(out)+1 and out[-1]['s'] is data['samples'][-2],'append')
        seq=session({**data,'samples':data['samples'][-2:]})[-1:]
    else:seq=session(data)
    for r in out:
        if r['confirm']:used.update(r['confirm']['ids']);reserved.update(r['tags'])
        seen.update(r['active'])
    for j,(s,a) in enumerate(seq,len(out)+1):
        progress(f'第 {j} 轮 · 复核供应与资金成本')
        prev=out[-1]if out else None;dt=gap(s,prev and prev['s']);b=s['books'];q=Quotes(b,1,False)
        delta=Counter(transitions(prev['active'],a,seen).values())if dt else Counter()
        tags=[];seen.update(a)
        shadow=available(b,reserved);v=again(prev['nom'],a,Quotes(shadow,1,False))if dt else None
        good=v if v and v['ev']['app']>1e-9 else None
        if good:
            assert not used.intersection(good['ids'])
            used.update(good['ids']);tags=reserve(good['ids'],a,Quotes(shadow,1,False));reserved.update(tags)
        pool={i:x for i,x in a.items() if i not in used};book=available(b,reserved)
        app=optimize(a,b,'app',nodes=15000)
        bank=optimize(a,b,'bank',nodes=15000)
        u=app if not used else optimize(pool,book,'app',nodes=8500)
        nom=u['plan'] if u['plan'] and u['plan']['ev']['app']>1e-9 else None
        ref=s['fixed'].get('cash',[]) if s['mode'] in SEED else []
        reprice=again({'ids':ref},a,q)if ref else None
        fixed=fill(ref,a,b)
        news=sorted({a[i].full for i in set(a)-set(prev['active'])}) if dt else []
        out.append(dict(s=s,active=a,dt=dt,app=app,bank=bank,nom=nom,confirm=good,closed=bool(good and (guarded_cash(good) or 0)>1e-9),
             fill=fixed,partial=bool(fixed and fixed['status']=='NODE_LIMIT')or any(t['status']=='NODE_LIMIT'for t in (app,bank,u)),tags=tags,used=len(used),delta=delta,ref=reprice,
             remain=len(set(ref)&set(a)),novel=len(news)))
    return out
def details(v,a):
    return '<section><b>'+escape(v['label'])+'</b><p>原价 $%.3f，匹配第二笔的毛期望 $%.5f。按 2%% 卖费和 3%% 加价估计，单炉亏损概率 %.1f%%。所有产物退至第三笔后，期望 %s 美元。最大产物回款占比 %.1f%%。</p>'%(v['ask'],v['g'][1],100*v['loss'],money(v['ev']['third']),100*v['peak'])+table(['本轮编号','材料','磨损','价格'],[[escape(i),escape(a[i].full),escape(a[i].raw),f'{a[i].price/1000:.3f}']for i in v['ids']])+table(['产物','概率','磨损','买一','买二','买三'],[[escape(o['n']),f"{o['p']:.2%}",f"{o['w']:.6f}",*[('—' if not k else f'{k/1000:.3f}')for k in (o['q']+[0]*3)[:3]]]for o in v['pout']])+'</section>'
def page(h):
    j=h[-1];r=[];v=j['bank']['plan'];cnt=sum(bool(x['confirm'])for x in h)
    for t in h:
        a=t['app']['plan'];k=t['bank']['plan'];u=t['s'].get('discovery',{});q=t['ref']
        r.append([when(t['s']['end']),len(t['active']),str(t['delta']['new']) if t['dt'] else '—',str(u.get('names','—')) if type(u.get('names'))==int else '—',
            money(a and a['ev']['app']),money(a and a['ev']['off']),money(k and full(k)['cash']),
            ('低于门槛风险'if k and guarded_cash(k) is None else '可逐项计' if k else '缺价'),money(t['confirm'] and t['confirm']['ev']['app']),
            f"{t['remain']}/10" if t['s']['mode']in SEED else '—',money(q and full(q)['cash']),'部分' if t['partial'] else '完成'])
    b=cards([('已保存轮数',len(h)),('两轮确认 · 平台',cnt),('其中满足示例出金',sum(t['closed']for t in h)),('已占用材料',j['used'])])
    b+='<section><p>均先剔除最高一笔匹配买单，排除能出 Tec-9 的整组材料。平台列按售价扣 2% 和材料留 3%，6% 列对同一配方换费重算。出金列按另一个目标搜索，保留 3% 回款折让、2% 卖费、入金和提现成本，余额低于门槛时仅显示账面估计。原篮指 3.7 冻结的十个材料编号。</p>'+table(['时间','在售','新编号','搜名','平台','改 6%','出金估值','出金检查','确认平台','原篮在售','原篮出金估值','求解'],r)+'</section>'
    if v:
        b+='<h2>最近一轮 · 出金模型候选</h2>'+details(v,j['active'])+calculator(v['ask'],v['g'][1],'初始值取最近一轮出金目标候选，按剔除最高买单后的第二笔计。')
    else:b+='<section>最近一轮没有得到买单覆盖完整的独立配方。缺价或搜索不足不能推断为亏损。</section>'
    if (sel:=j['app']['plan']) and (not v or set(v['ids'])!=set(sel['ids'])):b+='<details><summary>平台循环候选</summary>'+details(sel,j['active'])+'</details>'
    if j['fill']:
        q=j['fill']['plan']
        b+='<h2>保留原篮剩余材料</h2><section>先锁定仍在售的八或九件，补足空位后按第二笔买单重算。如果卖费、成本或买价变化，需重新估计。'
        if q:
            inc='、'.join(escape(j['active'][i].full)for i in q['newids'])
            b+=f"<p>补入 {inc}。示例出金估值 {money(full(q)['cash'])}。同磨损与相同产物条件下，补料合计保本上限约 ${q['cap']:.3f}，未计最低金额门槛。负值表示即使补料免费仍不足。</p>"
        else:b+='<p>本轮没有取得符合报价和磨损要求的补位候选。</p>'
        b+='</section>'
    if j['s']['mode'] in SEED:
        names=SEED[j['s']['mode']]['target']
        b+='<h2>冻结目标的买单覆盖</h2><section>这里只统计双次核验后留下的订单，具体磨损还须逐一匹配。匿名买单可能属于同一买家。'+table(['目标产物','两次一致的订单数','其中匿名'],[[escape(n),len(j['s']['books'][n]['orders'])+len(j['s']['books'][n]['unknown_quotes']),len(j['s']['books'][n]['unknown_quotes'])]for n in names])+'</section>'
    b+='<h2>机会去重与覆盖时长</h2><section>每轮预先提名最多一组平台正期望配方，30 分钟内下一轮同十件仍为正才计入。每次确认后排除十个材料编号，并对每种可能产物的第二笔扣一份容量。出金确认是其中所有产物均够最低提现且示例出金期望为正的子集。未扣 7 天后的价格变化，不代表实际成交。材料多轮按单次运行内编号去重。搜索有上限，部分表示候选不一定最优。'
    days=daywindows(h)
    b+=(table(['起点','采样数','平台确认','其中出金','未搜完轮次'],days)if days else '<p>没有连续 24 小时的采样，不外推日频。</p>')+'</section>'
    return page37('材料补位与资金循环','只读核验。表内金额为每炉美元。缺报价显示为横线。',b+sources())
def delayed_page(first,later_run):
    require(first['mode']==later_run['mode'],'mode')
    h=analyse(first);seq=session(later_run);rows=[]
    if stamp(seq[-1][0]['utc'])-stamp(h[0]['s']['end'])<timedelta(hours=168):raise collector.Problem('SEVEN_DAYS')
    used=Counter()
    for r in h:
        if not (p:=r['confirm']):continue
        base=r['s']['end'];when0=stamp(base)+timedelta(hours=168)
        t=next((s for s,_ in seq if stamp(s['utc'])>=when0),None)
        if not t:rows.append([when(base),'未到期','—','—','—','—']);continue
        q=Quotes(available(t['books'],used),1,False)
        ten=[r['active'][i]for i in p['ids']];u=calc(ten,q);gross=sum(o['p']*(o['q']+[0,0])[1]/1000 for o in u['out'])
        for c in {x.col for x in ten}:
            for n,w in outputs(ten[0].tier,c,ten[0].st,sum(x.w for x in ten)/10):
                ladder=q.fits(n,w)
                if len(ladder)>1:used[ladder[1]['tag']]+=1
        rows.append([when(base),when(t['utc']),f"{(stamp(t['utc'])-when0).total_seconds()/3600:.1f}",money(p['ev']['app']),money(.98*gross-1.03*p['ask']),f"{u['missing']:.1%}"])
    return page37('解锁后重估','按早期平台确认记录，固定材料磨损和原成本。','<section>从确认时起满 168 小时，采用首次可见的同模式后续买单。缺第二笔按零处理。按时间顺序对各可能产物预留一份匹配买单容量。平台列按 2% 卖费、3% 材料缓冲，暂未计充提。真实收货可能更晚。</section>'+ (table(['原确认','复核','迟于解锁小时','原平台','复核平台','缺价权重'],rows)if rows else '<section>没有通过两轮的确认记录。</section>'))
