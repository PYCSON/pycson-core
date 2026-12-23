from batch38 import *
from extra371 import four
from dash37 import page37,table,money,cards,sources
import json
from html import escape
from pathlib import Path
def num(v):return money(v,3)
def snip(name,desc,body):
    return '<section><h3>'+name+'</h3><p>'+desc+'</p>'+body+'</section>'
def local():
    fields=[('sell','卖费 %',2,99),('slip','回款折让 %',3,99),('extra','额外回落 %',0,99),('up','材料加价 %',3,100),('infee','入金费 %',3.9,99),('flat','入金固定费 $',.35,500),('draw','提现费 %',1.5,99),('wire','网络费 $',1,500),('fx','换汇损失 %',1,99),('apr','占资年率 %',5,100),('days','占用天数',14,3000),('other','整批其他费用 $',0,10000)]
    b='<h2>换成你的成本</h2><section><p>首行为扩展四炉，其后五组保持各自选定的配方，仅重算现金流。尝试把额外回落从 0 改成 0.5，或把卖费改为 6。所有修改只在本页生效。</p><div class="lab">'
    b+=''.join(f'<label>{t}<input type="number" min="0" max="{mx}" id="{k}" value="{v}" step="any"></label>' for k,t,v,mx in fields)
    b+='''</div><p><button id="reset">还原示例</button></p><div id="adjust" aria-live="polite"></div>
    <p class="sub">预付额为所有材料总价加预留，再加一次入金费用。净值为毛回款依次扣卖费、折让、额外回落、提现比例费和固定费，再折算汇损，最后扣预付额、单利占资及其他费用。剩余空间为从当前估计毛回款再降多少就归零。负值表示已低于保本。默认按比例计算，未模拟逐笔取整、税费、通道限额或延迟追加成本。</p></section>
    <h2>用 3.7 的实际买单复核</h2><section><p>选一份普通保密级 <b>check37_Cla_Normal_*.json</b>。文件只在本页读取，不联网，不需要密钥。这里跟踪 10:34 的固定十件与 8 种产物，单炉单独承担充提费用。10:58 后新配方有 12 种产物，不能用原配方的买单代替。</p>
    <p><input type="file" id="upload" accept=".json"><button id="clear">清除</button></p><p id="msg" aria-live="polite">尚未导入。每轮追踪关键 Falak 是否仍在售。</p><div id="localgrid"></div>
    <p class="sub">覆盖数依次显示第 1、2、3 条合格订单能覆盖多少种产物。采用程序两次核验后留下的可匹配条目，包含匿名单，同价不同单分开算。缺材料或缺该档报价显示「—」，不能视为零。动态替代方案请看 3.7 同名 HTML。此处不模拟交割后的订单消耗。</p></section>'''
    a=get('refitdata')
    ex=[dict(name=name,ask=sum(z['ask']for z in a[s]['st']),gross=a[s]['stats']['gross'],size=len(a[s]['st']))for s,name in zip(STEMS,LABEL)]
    extra,info,_=four()
    ex.insert(0,dict(name='11:02 · 扩至四炉',ask=sum(z['ask']for z in extra),gross=info['gross'],size=len(extra)))
    seed=a['replay_market']['anchors']['Cla_Normal'];o=plans('replay_market')['Cla_Normal']['out']
    pivot=get('W_vol50_Cla_Normal')['d'][get('pivot_vol50_Cla_Normal')['removed']]
    pairs=[('anchor',seed),('outcomes',[{k:x[k]for k in ('n','p','w')}for x in o]),('examples',ex),('pivot',[pivot[1],float(pivot[2])])]
    return b+'<script>'+''.join('const '+k+'='+json.dumps(v).replace('<','\\u003c')+';\n'for k,v in pairs)+(LAB/'local371.js').read_text(encoding='utf8')+'</script>'
LABEL=['10:34','10:38','10:45','10:58','11:02']
def header():
    a=get('refitdata');m=a['later']['stats']
    b='<section><small>12 月 23 日　 /　 10:33:48 — 11:03:25　 /　 五组双快照</small><h3>执行判断　继续观察，暂不实投</h3>'
    b+=cards([('最新三炉预付',f"${m['debit']:.2f}"),('模型净期望',num(m['expected'])),('整批盈利概率',f"{m['win']:.1%}"),('整批盈亏中位数',num(m['median']))])
    b+='''<p>最新配方合计 30 件材料。模型平均只多出约 17 美分，毛回款再跌约 0.16% 就会抹平。一个 AK-47 产物贡献约 41% 的毛期望。仅该项跌一成，整批净期望变成约 −$4.16。</p><p class="note">本页是公开报价下的情景试算。买单限磨损与数量未知，挂牌在两次观测中出现也不保证交付。五组只覆盖约半小时，存在大量重复挂单。不能累计成日收益。</p></section>'''
    q=get('batches')['points'];rows=[]
    for i,(s,name)in enumerate(zip(STEMS,LABEL)):
        u=a[s];r=u['stats'];y=q[i];b0=y['refit'][0]
        assert abs(r['expected']-b0['lower'])<1e-6 and b0['upper']-b0['lower']<.0001
        rows.append([name,num(y['solo']),num(y['base']['expected']),num(y['real']['expected']),len(u['st']),num(r['expected']),f"{r['win']:.1%}",num(r['median']),f"{r['exit']:.1%}"])
    a4,n4,b4=four()
    b+=snip('最新组的改进　再补一炉普通军规级','额外十件挂牌合计 $1.596。四炉之间没有共用挂牌，也没有重叠的具体产物名称。按同一组公开报价，净期望比三炉增加约 8.4 美分。',table(['进阶模型','预付','净期望','盈利概率','中位数','再跌 0.5% 后'],[[label,f"{v['debit']:.2f}",num(v['expected']),f"{v['win']:.2%}",num(v['median']),num(v['expected']-.005*QFX*v['gross'])]for label,v in [('三炉',m),('四炉',n4)]])+'<p>四炉模型的保本余量只有 0.235%。继续加入第五、六炉会重用部分产物的买单价格，未核实成交深度，因此未将它们计入这项改进。</p>')
    b+='<h2>01　从单炉到账户净回款</h2>'
    b+=snip('固定费只交一次','基础情景预留材料 3%、回款 3%，卖费 2%，入金 3.9% 加 $0.35，提现 1.5% 加假设的 $1。进阶情景另扣换汇 1%、14 天资金占用按年率 5% 单利。实际通道未知。',table(['观察组','基础单炉','基础四炉','进阶四炉','重选炉数','重选净期望','盈利概率','盈亏中位数','够 $12 比例'],rows)+
    '<p class="sub">每组可从 8 个等级和版本组合中各选至多一炉。重选时放弃扣完比例费后无贡献的组。每组内按公开报价覆盖、避开磨损边界、排除可产出 Tec-9 的系列。产物以系列件数占比再均分，假设不同炉独立，按离散分布卷积。失败情景也列出试做值，随时可不做。未达提现线的结果只按账面折算。</p>')
    return b
def search():
    b='<h2>02　逐件搜索到底增加多少</h2>'
    rows=[]
    for s,name in zip(STEMS,LABEL):
        t=get('bench_'+s)
        rows.append([name,f"{t[2][1]:,}",*[num(x[2]) for x in t],num(t[2][2]-t[0][2]),num(t[2][2]-t[1][2])])
    b+=snip('同一套报价，三种搜索深度','仅普通保密级，基础单炉模型。按完整市场名称和外观分别截取最便宜 10 件、50 件，以及保留全部合格材料。五组平均模型增量依次为 $0.510 和 $0.168，五组均有改善。',table(['观察组','全量合格件数','每名 10 件','每名 50 件','全量','比 10 件多','比 50 件多'],rows)+'<p class="sub">这两条是自建基线。未取得其他产品同秒报价或可审计的成交账本，不能将差异归于某个竞品。</p>')
    rows=[]
    for s,name in zip(STEMS[-2:],LABEL[-2:]):
        p=plans(s);z={g:get('removed_'+s+'_'+g) for g in p}
        rows.append([name,sum(v['overlap']for v in z.values()),z['Cla_Normal']['overlap'],num(p['Cla_Normal']['score']-1.35),num(z['Cla_Normal']['upper_usd']-1.35),num(sum(max(0,v['upper_usd'])for v in z.values())-1.35)])
    b+=snip('同一笔挂牌只能消耗一次','假设 10:34 的四炉已经买走 40 件。先看各自新配方重用了几件，再剔除仍在售的原料重搜。末列为另开一批、各组至多一炉的乐观上限。未计额外汇损，亦未惩罚买单消耗。',table(['观察组','四炉重叠 / 40','保密重叠 / 10','保密原值','剔除后保密','剔除后整批上限'],rows)+
    '<p>另一次向前复核固定 10:58 的四炉。到 11:02 仍能对上 38/40 件，普通受限级少两件。普通保密级 10 件都在，但其中 7 件同时属于 10:34 原篮。再次看到同一批货，不能算成第二次独立机会。</p>')
    return b
def cap():
    af=get('full50_Cla_Normal');rf=get('full50_Res_Normal')
    assert rf['upper_usd']==0 and af['status']=='OPTIMAL_PRICED'
    for k in ['vol0_Cla_Normal','vol50_Cla_Normal','vol0_Res_Normal']:
        assert get('pivot_'+k)['check']['upper_usd']==0
    assert get('pivot_vol50_Cla_Normal')['removed']==get('pivot_vol0_Cla_Normal')['removed']
    p=get('portfolio_vol50_Mil_Normal');assert p['result']['upper_usd']==0
    b='<h2>03　多炉共用一次充提，能否靠量把利润补回来</h2>'
    rows=[]
    for s,t in zip(STEMS,LABEL):
        z=get('proof_'+s);assert z['result']['upper_usd']==0
        rows.append([t,f"{z['result']['total_unique']:,}",len(z['extra']),f"{z['upper']:.5f}",num(z['net_upper'])])
    b+=snip('回款再降 2%　五组都无法覆盖固定费用','对同组快照开放任意炉数，十件各用一次，允许所有买单无限次按相同价格成交。即便如此，只有普通军规级在扣固定费前还能产生正的增量。',table(['观察组','合格普通军规件数','主要稀缺件数','总增量上界','开批净期望上界'],rows)+'<p>允许完全不参与时可取零。上界只针对购买至少一炉的静态批次，不适用于跨日新挂单、不同计费路径或卖给未观察到的买家。</p>')
    rows=[]
    for cut in (0,50):
        a=get(f'portfolio_vol{cut}_Mil_Normal')
        assert a['result']['upper_usd']==0
        v=get('stress_later_Cla_Normal')[0]['ub'] if cut==0 else af['upper_usd']
        r=get('stress_later_Res_Normal')[0]['ub'] if cut==0 else rf['upper_usd']
        upper=a['upper']+v+r-FULLFIX
        rows.append([f'{cut/100:g}%',num(v),num(r),num(a['upper']),num(upper),num(upper-v)])
    b+=snip('最新组　仅回落半个百分点就越过保本线','最新的普通保密级共有 93,433 件合格材料。删去一件 M4A4 | Falak（战痕累累，磨损 0.49465126，挂牌约 $15.419）后，余下 93,432 件在进阶成本下没有正增量配方。因而这些正增量配方最多执行一次。普通受限级另有自己的单件瓶颈。',table(['额外回落','保密上界','受限上界','军规合计上界','开批净上界','缺这件 Falak 时'],rows)+
    '<p>各列已计比例费、汇损和占资，整批另扣一次约 $1.34067 的固定成本。0.5% 下三类贡献上界分别为 $0.65384、$0、$0.51116，合计也不够。若没有额外回落，正上界本身不能证明有可执行组合。</p>')
    b+='<details><summary>上界为什么能限制任意炉数</summary><p>在同组快照中给每件稀缺军规材料记一个非负金额，再给所有材料加极小的向上取整余量。把这些金额加到材料成本上，重新对完整合格材料池进行单炉搜索，确认没有正值。故任一炉的原贡献都不超过它使用的金额之和。各炉不能复用材料，全体金额求和即为任意炉数的上界。金额由线性规划拟合，再经放大一百万倍的整数价格复核。求解时按百万分位向有利于盈利的方向舍入。表格为四舍五入展示，程序保留完整数值。</p><p>其他等级若单炉贡献已非正，则增加炉数无法改善。保密与受限另用移除关键件的复算限制最多一炉。上述结论限于已解析的十件同级合同、完整报价、模型磨损边界保护 0.0005 和收录系列，按挂牌号去重。未计交付失败，未验证同物换号或卖家本人身份。</p></details>'
    return b
def appendix():
    b='<h2>数据与执行边界</h2>'
    rows=[]
    for s,t in zip(STEMS,LABEL):
        x=get(s);v=list(x['info'].values())
        rows.append([t,' / '.join(when(z['t'])[-8:]for z in v),' / '.join(when(z['bid'])[-8:]for z in v),f"{sum(x['live'].values()):,}"])
    b+=snip('同一平台，配对观测','同一挂牌两次可见且关键属性保持一致，材料取两次高价。产物估价取两次公开最高买价和两次最低卖价之中的最低值。买卖源分开更新，时间差最多 80 秒。双次出现无法证明连续在售。',table(['组别','挂牌时间','买单时间','匹配材料记录'],rows)+'<p>最后一组的普通保密级为 Arabesque ×4、Clutch ×1、Falchion ×1、Kilowatt ×2、Revolution ×1、Snakebite ×1。已避开 Tec-9，仍集中于 AK-47 | Consequence of the Jinn（久经沙场）。即使买单当时能成交，也无法保证材料解锁后价格不变。</p>')
    b+='<section><h3>下一轮怎样判定是否值得投入</h3><p>优先用 3.7 第 6 项普通保密级，先用第 4 项单轮试通。跟踪原十件、动态补料和第二、第三条条件匹配的订单。确认后扣除材料及买单数量，避免重复记机会。保留观测失败与缺价的时间。再于足够的延迟后复核，用同一个真实费率口径比较报价与净回款。</p><p>公开功能参考　<a href="https://tradeupbot.app/">TradeUpBot</a>　<a href="https://www.tradeupspy.com/">TradeUpSpy</a>　<a href="https://skinbase.io/tradeup/finder">Skinbase</a>。没有同一时点第三方的成交记录可用于比较。</p></section>'
    return b+sources()
def main(path):
    b=header()+search()+cap()+local()+appendix()
    html=page37('搜索有增量，利润能否兑现？','PYCSON 3.7.1　·　逐件配料、资金占用与多炉容量验证　·　普通保密级实测入口',b)
    html=html.replace('3.7　　 研究记录','3.7.1　　 盈利验证').replace('</style>','input[type=file]{max-width:100%;margin-right:10px}.sub{font-size:14px;color:#4b6161}summary{cursor:pointer}td,th{padding:9px}.pos{color:#126b50}.neg{color:#a34025}</style>')
    Path(path).write_text(html,encoding='utf8')
if __name__=='__main__':main(sys.argv[1] if len(sys.argv)>1 else 'PYCSON_371.html')
