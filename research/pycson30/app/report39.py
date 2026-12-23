"""Render only the verified 23 December case, never a live signal."""
from dash37 import page37,cards,table,sources,money
from html import escape
from pathlib import Path
import json,sys

def render(d):
    r=d['results'];flow=d['chain'][-2];proof=d['chain'][-1]['proof']
    if (r['cash']['cases']!=64 or r['plain']['upper']>=0 or abs(proof['bound']+1.69574552)>1e-7
        or len(flow['runs'])!=3 or d['changes']['new']!=5205):raise ValueError('wrong dataset')
    x=d['benchmarks'][0]
    a='<style>select{max-width:100%}.tile{min-width:0}.scroll{max-width:100%}.hero{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:20px}.hero label{display:block}.hero input{display:block;width:100%} output{float:right;font-weight:700}.scale{display:grid;grid-template-columns:7em 1fr 4em;align-items:center;gap:10px;margin:8px 0}.scale i{background:#16796d;border-radius:3px;height:14px;display:block}.scale b{text-align:right}header small{line-height:2}.grid{grid-template-columns:repeat(auto-fit,minmax(155px,1fr))}#result{overflow-wrap:anywhere}</style>'
    a+=cards([('配对快照','8 组'),('现价正值','0 / 64'),('单炉压力上界',money(r['cash']['upper'],3)),('三炉路径期望',money(flow['flow'][2]['net'],3))])
    a+='<section><h3>先看结论</h3>去掉整个 Arabesque，包括 Falak，再去掉可能产出 Tec-9 的系列，仍找到能增加平台余额的混搭。但单独入金再提现会亏，连续做三炉也没有填平缺口。值得等的是新一批低价库存。<p class="note">这些快照只有公开最高报价。不能识别第二、第三笔买单、自有订单、买家限制或可售数量。下面的数字是条件估算。74 轮实测尚未纳入，当前没有交易信号。</p></section>'
    a+='<h2>01　利润花在了哪里</h2><section><h3>StatTrak 保密级　·　'+escape(x['label'])+'</h3><p>十件挂牌 $44.945，按产物概率折算的毛回款 $50.4821。逐项加入成本后，结果如下。</p>'
    a+=table(['成本层次','每炉期望变化 $'],[['挂牌与毛回款之差',money(x['gross']-x['ask'])],['采购预留 3%、卖费 2%、回款折让 3% 后',money(x['platform'])],['再计入金、提现、汇兑、14 天占资',money(x['net'])],['再将全部回款压低 2%',money(x['extra'])]])
    a+='<p>这十件在下一组全部还在，复算后的压力净期望仍为 −$3.672。按上述模型，80% 的产物概率对应单炉亏损。若只靠一件替换补齐 $1 目标，至少要节约 $4.358，同时保持各产物的磨损档、报价和概率不变。</p></section>'
    a+='<h2>02　低到多少才值得复查</h2><section><label for="case">固定十件组合</label> <select id="case">'+''.join(f'<option value="{i}">{escape(y["label"])}</option>'for i,y in enumerate(d['benchmarks']))+'</select>'
    a+='''<div class="hero"><label>十件总价下降 <output id="pct"></output><input id="disc" type="range" min="0" max="25" step=".1" value="0"></label><label>回款额外下跌 <output id="dip"></output><input id="shock" type="range" min="0" max="15" step=".1" value="2"></label></div><div id="result" aria-live="polite"></div><p class="sub">保持磨损和产物分布固定。滑块只是假设，无法证明能以目标价买到、能成交或存在第二笔买单。</p><button id="reset">还原观测价与 2% 压力</button></section>'''
    a+='<script>const cases='+json.dumps(d['benchmarks']).replace('<','\\u003c')+''';
const get=x=>document.getElementById(x),fixed=x=>x.toFixed(3);
function redraw(){
 const v=cases[Number(get('case').value)],p=Number(get('disc').value),h=Number(get('shock').value);
 const ask=v.ask*(1-p/100), k=(1+0.05*14/365),A=1.07017*k,B=v.gross*.92697759*(1-h/100)-.35*k-.99;
 get('pct').value=p.toFixed(1)+'%';get('dip').value=h.toFixed(1)+'%';
 const cap=t=>fixed(Math.floor((B-t)*1000/A)/1000);
 get('result').innerHTML='<strong>净期望 '+fixed(B-A*ask)+' 美元</strong><br>原价 $'+fixed(v.ask)+'　调整后 $'+fixed(ask)+'<br>保本总价上限 $'+cap(0)+'　预留 $1 的总价上限 $'+cap(1);
}
['case','disc','shock'].forEach(i=>get(i).addEventListener('input',redraw));get('reset').onclick=()=>{get('disc').value=0;get('shock').value=2;redraw()};redraw();</script>'''
    a+='<h2>03　连续做三炉，钱够不够</h2><section><p>只入金一次，首炉可用余额 $46.29335。三炉的 30 件材料互不重用。假设买单每次都恢复，资金够才继续，余额不足立即退出。按做过的炉数每炉计 14 天占资。</p>'
    for j,p in enumerate(flow['flow']):
        v=p['reach'][-1]
        a+=f'<div class="scale">能开第 {j+1} 炉<div style="background:#e6efed"><i style="width:{v*100:.1f}%"></i></div><b>{v:.0%}</b></div>'
    a+=table(['顺序','十件配比','该炉平台增量 $','做到此炉为止的整段期望 $','整段亏损概率'],[[j+1,escape(v['label']),money(v['inc']),money(f['net']),f"{f['loss']:.1%}"]for j,(v,f) in enumerate(zip(flow['runs'],flow['flow']))])
    a+='<p>三炉固定顺序里，最多做两炉比最多做三炉稍好，但都亏损。到达率来自逐个展开产物概率，未假设你能提前知道结果。</p></section>'
    a+='<h2>04　换顺序能改变结论吗</h2><section><p>将最后两组配对快照合并为 951,595 件可区分的材料记录。允许每件取两组中较低的报价、每款产物取较高的回款，忽略时间错位，免掉占资成本，允许买单反复恢复。保留每个系列最多六件、单个产物卖后至少 $12、回款再跌 2% 的要求。</p>'
    a+='<p>除 StatTrak 保密级外，其余七组均无正的平台增量。给 28 件材料分配总计 $1.46157 的计算权重，重新搜索后，任何一炉的平台期望增量都不超过它消耗的权重。相同材料只能用一次，所以整批正增量也不会超过这笔数。权重仅用于证明上限，不是额外收费。</p>'
    a+='<p>只做平台正增量的方案，第一炉至少需要 $27.89343 余额。一次入金、一次提现，整段净期望上界为 <b>−$1.6957</b>。即使只使用 $5 入金下限，放宽首炉选择，上界也只有 −$0.2340。新库存、报价变化、其他渠道或更低实际费率都可能改变结论。</p></section>'
    a+='<h2>05　哪些新材料有用</h2><section><p>12:49–12:51 固定八套十件组合，再用 12:57–12:59 的材料做复查。两组共有 943,475 件，前组独有 2,915 件，后组独有 5,205 件，共有材料中 10,421 件降价。初见未必代表新上架。八套原配方的 80 件均能重新找到。</p>'
    zh={'Cla':'保密','Res':'受限','Mil':'军规','Ind':'工业','Con':'消费'}
    def title(g):return ('ST ' if g.endswith('_ST')else '普通 ')+zh[g.split('_')[0]]
    a+=table(['后组 · 美元','保留原配方','重配示例','压力上界','再禁五系列上界','变动件再降 10% 上界'],[[title(x['g']),*[money(x[k],3)for k in ('follow','refit','bound','other','fresh')]]for x in d['frozen']])
    a+='<p>额外禁用 Gallery、Kilowatt、Prisma 2、Danger Zone、CS20，检验是否又依赖新的核心。变动件只包含初见或已降价材料。动态重配从全组另找十件，表中示例可能低于上界。正上界不保证存在正值方案。</p></section>'
    a+='<h2>06　实价与假设折扣分开看</h2><section>'
    labels=[('plain','现价 · 不限系列件数，不要求提现门槛，不加额外压力'),('cash','现价 · 混搭、提现门槛、额外压力'),('other0','现价 · 再禁五个系列'),('oneNew','现价 · 至少一件变动材料'),('threeNew','现价 · 至少三件变动，不限系列件数'),('fresh10','模拟 · 仅变动材料再降 10%'),('fresh15','模拟 · 仅变动材料再降 15%'),('cut5','模拟 · 全部材料降 5%'),('cut10','模拟 · 全部材料降 10%'),('other10','模拟 · 全降 10% 且再禁五系列')]
    a+=table(['情景','组数','检出正值','待定','最高示例 $','最高上界 $'],[[k,v['cases'],v['positive'],v['pending'],money(v['best'],3),money(v['upper'],3)]for j,k in labels for v in [r[j]]])
    a+='<p>变动情景使用 5 组有前后对应关系的数据。待定表示上界为正，未找到实际可配的正值十件。每一格是一个时间段与一个材料类别，不是独立交易。模拟折扣不计为真实机会。</p></section>'
    a+='<details><summary>八组快照、算法与费用口径</summary>'+table(['北京时间 · 2026-12-23','两次可核对材料','产物及其他公开报价条目'],[[' – '.join(p['t']),f"{p['assets']:,}",f"{p['valid']:,}"]for p in d['panels']])
    a+='<p>每组对两次材料取较高价，回款取两次公开最高买单和观测最低挂牌的较低值。快照时间不完全同步，部分报价和材料重复。标准十件合同按系列件数分配概率，系列内等概率。排除缺报价、分界点附近 0.0005 以内以及未通过核验的记录。磨损分区按整数向外放宽，用支持直线求上界，候选再按分数复核。</p><p>采用已连接应用的卖费 2%、银行卡入金 3.9% 加 $0.35、示例提现 1.5% 加假设网络费 $1。另计材料预留 3%、回款折让 3%、换汇损耗 1%、年率 5% 和每炉 14 天。未计税务、账户限制、履约失败、交易撤回和价格跳空。一次入金采用 $5 下限。实际条件以账户为准。</p></details>'
    return page37('摆脱 Falak 后，哪一层开始亏损','2026 年 12 月 23 日　·　跨系列重配与单次入金测试　·　11:21–12:59 北京时间',a+sources()).replace('3.7　　 研究记录','3.9　　 独立路线')
if __name__=='__main__':
    Path(sys.argv[2]).write_text(render(json.loads(Path(sys.argv[1]).read_text(encoding='utf8'))),encoding='utf8')
