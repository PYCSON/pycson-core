"""Public results. All example amounts are USD, no individual identifiers."""
from inventory312 import *
def opt(v):return '—' if v is None else f'{v:.3f}'
def t312(ts):
    return datetime.fromtimestamp(ts,timezone(timedelta(hours=8))).strftime('%H:%M:%S')
def form(panels):
    import json
    rows=[]
    for c,q in panels.items():
        for name,key in [('公开报价','best'),('历史第二笔重配','second')]:
            z=q[key];n=sum(x[0].startswith('M4A4 | Falak (')for x in z['inputs'])
            f=sum(x[2] if x[4]=='M'else x[1] for x in z['inputs']if x[0].startswith('M4A4 | Falak ('))/1000
            rows.append([c+' · '+name,z['ask'],z['mspend'],z['gross'],n,f,z['mcount'],z['outcomes']])
    fields=[('plus','M 额外采购加价 %',0),('loss','回款再跌 %',0),('sale','卖费 %',2),('days','总占资天数',14),('fee','M 入金费 %',3.9),('fixed','M 入金固定费',.35),('goal','单炉净值目标',1)]
    a='<section><label>选择配方　<select id="route">'+''.join(f'<option value="{i}">{o[0]}</option>'for i,o in enumerate(rows))+'</select></label><div class="lab">'
    a+=''.join(f'<label>{n}<input id="{k}" step="any" min="0" type="number" value="{v}"></label>'for k,n,v in fields)
    a+='</div><button id="reset">恢复假设</button>　<button id="stress">试算回款再跌 5%</button><p id="result" aria-live="polite"></p>'
    a+='<p>只改变当前配方。历史对照只调整第二笔情景。M 指 Market.CSGO，W 指 Waxpeer。Falak 上限为只改动 M 端 Falak 单价、其余材料和回款不动时的平均挂牌价。不可据此替代实际磨损核对。最低入金 $5，剩余余额按提现和换汇折损计值。</p></section>'
    return a+"""<script>
const db=DATA,el=k=>document.getElementById(k),fields=[...document.querySelectorAll('input')];
function fmt(x){return (x<0?'−$':'$')+Math.abs(x).toFixed(4)}
function go(){
 const [nm,u,m,g,n,f,mc,out]=db[+el('route').value], w=u-m, dest=el('result');
 const [plus,loss,sale,days,fee,fixed,goal]=fields.map(v=>v.valueAsNumber);
 if(fields.some(v=>!Number.isFinite(v.valueAsNumber)||v.valueAsNumber<0||v.valueAsNumber>100000)||loss>100||sale>100){dest.textContent='请填写有效非负数，卖费和跌幅不能超过 100%。';return;}
 const carry=1+.05*days/365,net=(1-sale/100)*.97*.98*.985*.99*(1-loss/100);
 function fund(amt,p,k){return (Math.max(5,amt*1.03)*(1+p/100)+k)*carry-Math.max(0,5-amt*1.03)*.985*.99}
 function cost(t){return (mc>0?fund(t*(1+plus/100),fee,fixed):0)+(mc<10?fund(w,3.9,.35):0)+.99}
 const all=cost(m),ev=g*net-all,risk=out.reduce((a,v)=>a+(v[2]*net/1000<all?v[1]:0),0);
 const ok=out.every(v=>v[2]/1000*(1-sale/100)*.97*.98*(1-loss/100)>=12);
 let cap='无法达到';
 if(n&&mc>0&&g*net-cost(m-f)>=goal){
   let lo=0,hi=g+1;
   for(let i=0;i<55;i++){let x=(lo+hi)/2;if(g*net-cost(m-f+n*x)>=goal)lo=x;else hi=x}
   cap=fmt(lo);
 }
 dest.textContent='成本及固定费 '+fmt(all)+'　净期望 '+fmt(ev)+'　单炉亏损概率 '+(risk*100).toFixed(1)+'%　Falak 均价上限 '+cap+(ok?'':'　部分产物低于单次提现门槛，不能按单炉结算。');
}
for(const v of fields)v.oninput=go;
el('route').onchange=go;el('reset').onclick=()=>{fields.forEach(v=>v.value=v.defaultValue);go()};
el('stress').onclick=()=>{el('loss').value=5;go()};go();
</script>""".replace('DATA',json.dumps(rows,ensure_ascii=False).replace('<','\\u003c'))
def build312(z):
    b=z['panels'];a=b['A']['best'];same=a['sameWax'];hold=z['inventory']['Cla_Normal'];g=z['groups']
    body=cards([('去重后材料',f"{z['total']:,}"),('A 组同十件节约',f"${same['ask']-a['ask']:.3f}"),('A 组模型净期望',f"+${a['cash']:.3f}"),('已执行交易','0')])
    body+='<section><h2>跨平台价差足以改写结果，稳定性尚未通过</h2><p>三组普通保密级正值候选都依赖 Arabesque。各组使用公开买价上限，单炉仍可能大幅亏损。跨时段出现的同一件饰品只算一件。三个候选共用到 %d 件不同材料，Falak 只有 %d 件。没有实买或跨过交易保护期的成交验证。</p></section>'%(z['distinct'],z['falak'])
    body+='<h2>01　逐件比价与毛回款</h2><section>2026 年 12 月 23 日，北京时间。W 是 Waxpeer，M 是 Market.CSGO。各平台两次均可见才保留，采购取较贵的一次，同一件跨平台只选一个卖价。M 的转移评分至少 90，不能解释成成功率。'+table(['组','源数据时段','去重件数','两边都有','M 更低且达标','行情偏差上限','新增入选 / Falak'],[[c,t312(v['meta']['first'])+'–'+t312(v['meta']['end']),f"{v['meta']['counts']['assets']:,}",f"{v['meta']['counts']['dual']:,}",f"{v['meta']['counts']['cheaper90']:,}",str(max(map(abs,v['meta']['skew'])))+' 秒',str(v['new'])+' / '+str(v['newFalak'])]for c,v in b.items()])
    body+='<p>出口采用 W 两次公开最高买价与最低卖价中的较低值。公开数据看不到完整限制、自单和买单深度。表中的上界仅对本次覆盖集和报价模型有效。双平台列按合并后候选计，可能因固定费用而低于单平台找到的解。</p>'+table(['组','W 单独上界','M 单独候选','双平台挂牌','毛期望','模型净期望','再跌 5%','亏损概率','最大单款贡献'],[[c,money(v['other']['W0-all']['ub']),money(v['other']['M90-all']['cash']),opt(p['ask']),opt(p['gross']),money(p['cash']),money(p['down5']),f"{p['risk']:.0%}",f"{p['peak']:.1%}"]for c,v in b.items()for p in [v['best']]])+'</section>'
    for c,v in b.items():
        p=v['best'];sw=p['sameWax']
        body+='<details '+('open'if c=='A'else'')+'><summary>'+c+'　'+escape(p['label'])+'</summary>'
        body+=f"<p>同十件只用 W 的挂牌合计 {opt(sw.get('ask'))}，净期望 {money(sw.get('cash'))}。最小磨损边界距离为 {p['margin']:.6f}。缺同件报价时留空。</p>"
        body+=table(['材料','W','M','M 评分','选取'],[[escape(n),opt(x/1000 if x else None),opt(y/1000 if y else None),r if y else '—',s]for n,x,y,r,s in p['inputs']])
        body+=table(['产物','概率','预计磨损','毛回款','该结果净值'],[[escape(n),f'{prob:.1%}',f'{w:.6f}',opt(y/1000),money(p['cash']+(y/1000-p['gross'])*float(R)*.98)]for n,prob,y,w in p['outcomes']])+'</details>'
    body+='<h2>02　跨时间积累是否有用</h2><section>锁定 A 的十件，优先模拟拿下相对 W 节约最多的材料，统一在 C 估值。库存提前占用按年 5% 加计。预先固定的实验不补位。三组以第二次读取完成为观察点，B 的部分首读早于 A 锁定，B 两平台复读都晚于锁定。'
    body+=table(['策略','件数','已选报价','提前占资','末组净期望'],[[label,10-x['missing'],opt(x['exposure']),f"{x['carry']:.6f}",money(x['net'])]for k,label in [('first','A 一次拿齐'),('staged','3 + 3 + 4'),('six','6 + 0 + 4'),('last','C 再拿齐'),('oracle','逐件事后挑最低价')]for x in [hold['fixed']['B90-all'][k]]])
    body+='<p>下表另做动态补位。已模拟购入的材料必须保留，剩余位置允许变更系列。普通保密允许 Falak，两个 StatTrak 组采用独立限制。亏损起点仅作为诊断。所有方案都共享库存，不能直接相加。</p>'+table(['组','批次','原料更换数','已选合计','末组净期望'],[[k,'3+3+4'if tag=='334'else'6+4',x.get('swapped','—'),opt(x.get('exposure')),money(x['net'])]for k,row in z['adaptive'].items()for tag,x in row.items()])+'</section>'
    body+='<h2>03　撤价、分炉与买单压力</h2><section>撤价后重新配料。整档指 M 上每件不高于 $15 的 Falak，保留 W 端报价。每个候选都重新核算固定费用，整档与清除 Falak 列给出乐观上界。'+table(['组','低价件数','移除 14.995 上界','移除整档上界','无 Falak 上界','评分 100 候选','M 加价 3%','M 加价 6%'],[[c,sum(v['levels'].values()),*[money(v['stress'][k]['ub'])for k in ('level','shelf','noFalak')],money(v['other']['B100-all'].get('cash')),*[money(v['stress'][k].get('cash'))for k in ('plus3','plus6')]]for c,v in b.items()])
    body+='<p>依次移除上炉十件后，公开报价下的正值候选为 '+ '，'.join(c+' 组 '+' / '.join(f'{t:+.3f}'for t in v['disjoint'])for c,v in b.items())+'。共用出口，不能认定买单够用。低价军规另做逐炉合并，在本次逐炉移除路径上，计入最低入金和固定费用后仍为负，期望回款也低于单次提现门槛。</p></section>'
    body+='<section>早上 11:33 的普通保密订单只覆盖部分品种。限定历史每种产物都有不限定磨损的订单，用每笔与当组公开上限中较小者估值，按第二笔重新选十件，再固定这十件测试其他档。研究时点不同，不能当作同步成交。匿名订单可能来自同一买家。'
    body+=table(['组','历史第一笔','第二笔','第三笔','第四笔','第三笔初筛上界','第二笔留 $1 且第三笔保本还需降价'],[[c,*[money(y)for y in p['same'][:4]],money(p['thirdBound']),opt(max(0,1-p['cash'],-p['same'][2])/float(A))]for c,v in b.items()for p in [v['second']]])
    body+='<p>初筛上界允许少收一次入金费。进一步将 W 单独、M 单独、两边混合分开计算，再对界限仍有可能为正的组合做整数优化。三组均未找到按第三笔仍为正的解。下表为该历史子集的数值筛查上界，−0.05 是提前停止阈值，不能解释成最优配方的实际亏损。</p>'
    body+=table(['组','W 单独上界','M 单独上界','混合上界','兼顾两笔的材料合计上限'],[[c,*[money(v['tight'][k]['upper'])for k in ('W0','M90','B90')],f"{math.floor(1000*(p['ask']+min(p['cash']-1,p['same'][2])/float(A)))/1000:.3f}"] for c,v in b.items()for p in [v['second']]])
    body+='<p>采购上限只对上表第二笔选出的同一配方、相同采购平台与费率有效。B、C 的 AK 单款贡献均超过 52%，即使再降低约 0.31 至 0.35 美元的总成本也未通过 45% 集中度限制。</p>'
    for c,v in b.items():
        p=v['second'];body+='<details><summary>'+c+' 组　'+escape(p['label'])+'　挂牌 '+opt(p['ask'])+'</summary>'+table(['品名','W','M','选取'],[[escape(n),opt(x/1000 if x else None),opt(y/1000 if y else None),s]for n,x,y,r,s in p['inputs']])+'</details>'
    body+='</section><h2>04　反算采购上限</h2>'+form(b)
    body+='<h2>05　能否独立盈利</h2><section>同时排除 Arabesque、会产出 Tec-9 的系列和 Prisma 2。每系列最多 6 件，每种产物压力回款至少 $12。表内均为上界。事后合并允许提前知道三组全部库存并逐件挑最低价，出口按 C 计，不加跨组提前占资。'
    body+=table(['组别','A','B','C','三组合并','合并低费'],[[k,*[money(v['bounds'][k][2])for v in b.values()],money(q['upper']),money(q['lean'])]for k,q in z['inventory'].items()])+'<p>Cla、Res、Mil、Ind、Con 依次为保密、受限、军规、工业和消费级。ST 为 StatTrak™。低费情景无入金、换汇和固定费，仅计 1% 提现费，保留材料、卖费、折让及资金假设。负上界只排除所列条件。上界为正不构成可成交证据。</p></section>'
    body+='<section><h3>费用、数据与局限</h3>两平台统一采用入金 3.9% 加每平台 $0.35、最低 $5、采购缓冲 3%、资金年率 5% 占用 14 天。出口假设 W 手机端卖费 2%、回款折让 3% 后额外折让 2%、提现 1.5% 加 $1、换汇 1%。这些是研究假设，未核验个人费率、支付渠道、到账及税费。按同系列材料占比平分给下一等级产物，磨损先归一化，回避磨损档边界 0.0005 以内。没有测试实际发货或保护期后的买单。<p><a href="https://market.csgo.com/api/full-export/USD.json" rel="noreferrer">Market.CSGO 美元导出索引</a>　<a href="https://market.csgo.com/en/api" rel="noreferrer">接口说明</a></p></section>'
    return page37('跨平台比价与分批采购','2026.12.23　 /　 三组双读　 /　 只读研究，未进行交易',body+sources()).replace('3.7　　 研究记录','3.12　　 库存研究')
if __name__=='__main__':
    (ROOT/'PYCSON_312.html').write_text(build312(read(ROOT.parent/'aggregate312.json')),encoding='utf8')
