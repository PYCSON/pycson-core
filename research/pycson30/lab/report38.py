from radar38 import *
from dash37 import page37,cards,sources,table,money
from html import escape
from functools import lru_cache
import json
PANELS=['pulse','ahead','final38','hold38']
# --summary is restricted to rendering. Solvers never see summary inputs.
if __name__=='__main__' and len(sys.argv)==3 and sys.argv[1]=='--summary':
    summary=load(LAB.parent/'public-summary.json.gz')
    def get(n):
        return summary[n]
    sys.argv.pop(1)
def menu_size(d):
    return d.get('count',len(d['menu']))
def count_change(x):
    return x if isinstance(x,int) else len(x)
def cardcases():
    res=[]
    q=public(get('pulse')['top'])
    for k,g in [('away','Cla_Normal'),('away','Res_Normal'),('away','Mil_Normal'),('away','Cla_ST'),('one','Cla_Normal')]:
        data=get('radar_pulse_'+g+'_'+k)
        z=next(z for z in data['menu'] if z['slot'] and z['price']<=120000 and (z['exit_ok']or g=='Mil_Normal'))
        d=material(data['d']);t=[d[i]for i in z['ids']+[z['slot']]]
        plan=report(t,q);last=t[-1]
        assert k=='one' or all(x.col!=ARAB for x in t)
        assert not any(old(x)for x in t)
        l,h=I[unpack(last.full)[0]][2:]
        lo,hi=[(l+F(z[b])*(h-l))/100 for b in ('lo','hi')]
        assert lo<F(last.raw)<hi
        assert abs(plan['gross']-z['raw'])<1e-6
        res.append(dict(slot=last.full,locked=z['locked']/1000,ask=z['price']/1000,
            out=[dict(price=u['q'][0]/1000,p=u['p'],name=u['n'],wear=u['w'])for u in plan['out']],gross=plan['gross'],
            low=math.ceil(lo*10**7)/10**7,high=math.floor(hi*10**7)/10**7,wear=last.raw,cap=z['cap'],base=z['base'],label=plan['label'],
            inputs=[[x.full,x.price/1000,x.raw]for x in t[:-1]]))
    return res
def price():
    a=cardcases();b='<h2>01　反算第十件的最高价</h2><section><p>选择一个真实快照案例，固定另外九件。前四组完全排除 Arabesque，最后一组允许不同磨损的 Falak 作对照。这里可直接改成本和盈利门槛，不会发出交易。</p><label>观察材料　<select id="plan">'
    for j,x in enumerate(a):b+=f'<option value="{j}">{escape(x["slot"])}</option>'
    b+='</select></label>'
    for j,x in enumerate(a):
        b+='<div class="basket"'+(' hidden'if j else '')+'><h3>'+escape(x['label'])+'</h3>'
        b+=f"""<p>另九件合计 <b>${x['locked']:.3f}</b>　·　估计毛回款 <b>${x['gross']:.3f}</b>　·　当时同系列对应区间最低价 <b>${x['ask']:.3f}</b></p>
        <p>该皮肤的磨损须严格落在 <b>{x['low']:.7f} 至 {x['high']:.7f}</b> 之间。样本磨损 {float(x['wear']):.8f}。若更换同系列皮肤，需重新换算磨损。按初始费用、不额外施压时，保本价约为 ${x['base']/1000:.3f}。</p>"""
        b+='<details><summary>复核九件材料与产物概率</summary>'+table(['材料','挂牌 $','实际磨损'],[[escape(n),f'{p:.3f}',f'{float(w):.9f}']for n,p,w in x['inputs']])+table(['可能产物','概率','输出磨损','参考价 $'],[[escape(o['name']),f"{o['p']:.2%}",f"{o['wear']:.8f}",f"{o['price']:.3f}"]for o in x['out']])+'</details></div>'
    def fields(items):
        return '<div class="lab">'+''.join(f'<label>{n}<input type="number" id="{i}" min="0" max="{m}" step="any" value="{v}"></label>'for i,n,v,m in items)+'</div>'
    b+=fields([('ask','第十件挂牌 $',a[0]['ask'],1e6),('goal','期望至少 $',1,1e5),('drop','额外回款跌幅 %',2,99),('fee','卖费 %',2,99),('fx','汇损 %',1,99)])
    b+='<details><summary>材料预留、充提和占资费用</summary>'+fields([('slip','基础折让 %',3,99),('up','材料预留 %',3,99),('fund','入金费 %',3.9,99),('flat','入金固定 $',.35,1e4),('wd','提现费 %',1.5,99),('wire','网络费 $',1,1e4),('apr','年化占资 %',5,99),('days','占资天数',14,5e3),('other','其他成本 $',0,1e5),('minin','最低入金 $',5,1e5),('minout','最低提现 $',12,1e5)])+'</details>'
    b+='<p><button id="reset">恢复这组的初始费用</button></p><div id="results">'+cards([(k,f'<span id="{i}"></span>')for k,i in [('触发价','need'),('仍需降价','gap'),('净期望 $','surplus'),('模型盈利概率','chance')]])+'</div><p class="note" id="alert" aria-live="polite"></p><p class="sub">费用为示例。触发价按千分之一美元向下取整。低于最低提现额的结果仅按账面折算。概率按输入系列件数占比再均分产物，未校准实际结果。此处仅改变本面板，不改变后文实验。</p></section>'
    return b+'<script>const cases='+json.dumps(a).replace('<','\\u003c')+';\n'+(LAB/'price38.js').read_text(encoding='utf8')+'</script>'

def research():
    groups=['保密','军规','受限','保密 ST','军规 ST','受限 ST','工业','消费']
    legs=[];moves=[];gates=[];scores=[];totals=[]
    first=[get('radar_pulse_'+g+'_one')for g in GROUPS]
    nwin=sum(d['stats']['unique']for d in first);nalert=sum(menu_size(d)for d in first)
    assert nwin==56255 and nalert==3433
    menu=get('radar_pulse_Cla_Normal_away')['menu']
    eligible=[z for z in menu if z['exit_ok'] and z['slot']]
    subsets=[eligible[:12],shortlist(eligible)]
    keep=[[],[]]
    for j,s in enumerate(PANELS,1):
        panel=get(s)
        ts=sorted(when(w[k])[-8:] for w in panel['info'].values()for k in ('bid','t'))
        start=ts[0]+' – '+ts[-1]
        results=[get('eval38_'+s+'_'+g)for g in GROUPS]
        ub=max(z['one']['ub']for z in results)
        assert ub<0 and all(z['one']['status'] in ('OPTIMAL_PRICED','NO_POSITIVE_PRICED')for z in results)
        totals.append([j,start,f"{sum(panel['live'].values()):,}",f"{sum(z['one']['n']for z in results):,}",money(ub)])
        u=results[0];fl=get('floor38_'+s)
        if 'away'not in u:
            assert all(x.col!=ARAB for x in material(u['line']['p']['d']).values())
            u['away']=u['line']
        assert all(ct['min_mills']==ct['reach_mills']for ct in fl.values())
        legs.append([j]+[money(u[k]['p']['ev'])for k in ('all','one','line','away')]+[f"${fl[k]['min_mills']/1000:.3f}"for k in ('one','away')])
        if j==1:
            scores=[[label,f"{x['one']['n']:,}",money(x['one']['ub']),money(x['one']['p'] and x['one']['p']['ev']),f"{a['stats']['unique']:,}",menu_size(a)] for label,x,a in zip(groups,results,first)]
            continue
        mp=get('map_'+s)
        for r,l in enumerate(subsets):keep[r].append(sum(all(mp['Cla_Normal']['to'][int(i)]for i in z['ids']) for z in l))
        v=[get('match_'+s+'_'+g+'_one')for g in GROUPS]
        pairs=get('pairmatch_'+s)
        moves.append([j]+[f"{sum(count_change(x[k])for x in mp.values()):,}"for k in ('new','cuts')]+[f"{sum(x[k]for x in v):,}"for k in ('retained','candidates','cheap','thick','triggered')])
        gates.append([j]+[f"{sum(x[k]for x in pairs.values()):,}" for k in ('rules','active','hits','passed')]+[get('match_'+s+'_Cla_Normal_away')['retained']])
    cap=[get('portfolio_pulse_ind0_Mil_Normal')['upper']]+[get('capacity38_'+g)['ub']for g in ('Res_Normal','Ind_Normal','Con_Normal')]
    b='<section><h3>本次判断　继续观察，尚不支持实盘</h3><p>四组市场里，排除原 Falak 后，没有在已覆盖且能完整定价的组合中找到单炉净期望为正的路线。把多个配方合在一起分摊固定成本，第一组仍有缺口。最值得跟踪的是低价材料能否及时补入，以及九件底料还能否同时买到。</p>'
    b+=cards([('首组入池材料','716,365'),('第十件价格区间',f'{nwin:,}'),('首组单件监控',f'{nalert:,}'),('后续达到保本线','0')])
    b+='<p class="note">这是 2026 年 12 月 23 日约 13 分钟的公开市场实验。采用两次公开最高买单和两次最低挂牌的最小值作为产物价格代理。它可能高于实际可匹配买单，也可能低于另一个时点的报价。下列结果不能用来代替个人报告中的逐笔验证。</p></section>'
    b+=price()
    b+='<section><b>如何使用第一个案例</b><p>首组 M4A1-S | Fatal Glitch 的样本价为 $20.472，保本上限约 $16.292，再压回款 2% 且要求净期望至少 $1 时，只能出到 $14.053。末组已经匹配不到底配中的一件 CZ75-Auto。即使此时看到目标价，也必须重算另外九件。</p></section>'
    b+='<h2>02　原件、同款与整系列分别剔除</h2><section><p>普通保密级，每组按当期报价重新搜索。前四个金额为候选净期望。后两列给出同一批可选材料不变时，为实现压力后 $1 目标所需的最小合计降价。两类问题的最优配方可以不同。</p>'
    b+=table(['组','允许原件','去原件','去所有 Falak','去 Arabesque','去原件需降','去系列需降'],legs)
    b+='<p>原件按 M4A4 | Falak 的磨损 0.494651258 附近识别，容差 0.0000001。同磨损的另一件也可能被排除。所有情景均排除能产出 Tec-9 的系列。第一组去掉同款的最优候选已不含该系列，因此沿用到整系列剔除列。</p><p>去系列后，最小缺口对应 Clutch 7 件、Revolution 1 件、Snakebite 2 件。首组十件 $28.496，估计毛回款 $28.702，压力后净期望 −$5.821。该配方最贵两件合计 $5.776，即使两件免费也不够 $6.362。只对这套固定材料而言，至少三件需变便宜。别的路线仍可能靠单件大降价过线。</p></section>'
    b+='<h2>03　新材料与双件补位</h2><section><p>以首组为基准，每档每个待补系列最多保留 20 个窗口。新见指首组没有匹配到该挂单，降价指同件的两次较高挂牌价变小。相邻组可反复包含同一件，不可按行累计。候选按新见或降价且符合系列和磨损的不同材料计，未要求九件还在。过线后还要复核整套。</p>'
    b+=table(['对照组','新见','降价','九件仍在的窗口','符合区间的件数','到保本价','到压力价','复核通过'],moves)
    b+='<p>再开放一个槽位，保留八件，检查两件同时新见或降价、合计磨损和总价满足条件的情况。每档最多抽取 1,000 个有在售对照的组合，每组仅保留一个磨损区间。最后一列单列去整个 Arabesque 的普通保密级单补实验，起始为 997 条，分母与其余列不同。</p>'
    b+=table(['对照组','两件联动规则','八件仍在','双件触线','通过','去系列九件仍在'],gates)
    b+='<p>原始单补名单在北京时间 11:29:37 记录校验值。第二、三组仅作历史重放。第四组所有源时间在这之后，但与第三组共用一次买单时间。双补和分散比较均为看到数据后的探索。未命中仅说明已监控的窗口未命中，不能排除采样间隙的短时机会。</p></section>'
    b+='<h2>04　同一件材料会牵连多少配方</h2><section><p>997 个去系列窗口里，两件末组未能匹配的底料分别被 707 个和 679 个窗口共用。前者是 M4A1-S | Fatal Glitch，后者是 CZ75-Auto | Yellow Jacket。两组有重叠。缺失可能源于撤单、数据缺失或成交，无法区分。</p>'
    rows=[]
    for name,l,vs in zip(['按所需折扣排序','每件底料最多用三次'],subsets,keep):
        rows.append([name,len(l),max(Counter(i for z in l for i in z['ids']).values()),*vs,f"{sum(1-z['cap']/z['price'] for z in l)/len(l):.1%}"])
    b+=table(['关注规则','起始','最高共用次数','第 2 组','第 3 组','第 4 组','平均所需折扣'],rows)
    b+='<p>分散监控让可继续复核的窗口增加，代价是所需折扣加深。这里仅检查底料是否仍匹配，不保证原价，也不代表这些配方能同时执行。</p></section>'
    b+='<h2>05　多炉合并是否能覆盖固定费用</h2><section><p>仅限第一组，去掉原件。放宽到无限同价买单和充足本金，任意多炉共用一次入金与提现，每件输入最多用一次。按比例成本计算各档可贡献的净额上界。没有额外施加 2% 压力。</p>'
    b+=table(['普通军规','普通受限','工业','消费','合计上界','一次固定成本','整批净上界'],[[*(f'{x:.6f}'for x in cap),f'{sum(cap):.6f}',f'{float(FIX):.6f}',money(sum(cap)-float(FIX),6)]])
    b+='<p>军规级给稀缺材料分配非负费用，再把费用加入每件价格，在原池按整数放大后复核没有剩余正贡献组合。其他三个有贡献的档位各自有一件必要材料，移除后该档再无正贡献。保密级及三个 StatTrak 档位在该口径下无正贡献。固定费折算包括入金固定费的占资以及网络费的汇损。若不操作，成本为零。</p><p class="note">这项上界约束同一时点、一次性预付的组合。它没有排除以后有新材料、资金多次滚动或实际费率更低的可能性。</p></section>'
    b+='<h2>06　覆盖范围与复核</h2><section>'+table(['组','源时间范围','两次匹配材料','筛后入池','八档单炉净上界最大值'],totals)
    b+='<p>每组独立配对，逐件核对名称和磨损等属性，材料取两次较高价格，合约输出距磨损分界至少 0.0005 且买单价格齐全。第一组分档如下。上界按比例项向乐观方向取整并放宽最低入金，候选净值则计入该门槛。只搜正贡献的档位若没有结果显示横线。</p>'+table(['种类','入池','单炉上界','候选净值','正预算窗口','保留监控'],scores)
    b+='<p>成本情景为材料预留 3%、卖费 2%、回款折让 3%、入金 3.9% 加 $0.35、提现 1.5% 加 $1、汇损 1%、年化 5% 占用 14 天。未计税费、履约失败或价格跳空。压力测试在此基础上额外下调毛回款 2%。单补先按价格与磨损选九件、再反算，搜索采用启发式，定价只对选定窗口成立。单炉净上界来自独立的全池定价搜索。</p></section>'
    b+='<h2>07　下一次如何验证</h2><section><p>先让 3.7 的普通保密级日观察跑完。打开 Start38.cmd，使用第 1 项导入最新累计 JSON。离线模式只能使用原轮次覆盖的材料和买单。新采集先选第 3 项试一轮，再选第 4 项短测或第 5 项日观察。保持单个采集窗口运行。</p><p>新池按普通保密、军规、受限分开，各有 1,650 个起始编号，分别轮换 204、270、264 个材料名称，每档跟踪 36 个产物名称。只选定部分磨损和产物，采集不到完整买单时不能判断收益。以上名单不含 Arabesque。逐笔使用第二条匹配买单，再用第三条对照，两轮相隔不超过 30 分钟才可确认。</p></section>'
    return page37('没有原 Falak，还差多少才值得做','公开市场研究　 / 　2026.12.23　 / 　四组配对观测　 / 　可离线改成本',b+sources()).replace('3.7　　 研究记录','3.8　　 反向捡漏').replace('</style>','[hidden]{display:none!important}select{max-width:100%;font:inherit;padding:7px}#results{overflow:visible}#results .grid{grid-template-columns:repeat(auto-fit,minmax(176px,1fr))} .tile b{overflow-wrap:anywhere} @media(max-width:540px){.tile b{font-size:23px}.grid,#results .grid{grid-template-columns:1fr 1fr}.tile{padding:12px}.lab{grid-template-columns:1fr 1fr}}</style>')
if __name__=='__main__':
    Path(sys.argv[1]).write_text(research(),encoding='utf-8')
