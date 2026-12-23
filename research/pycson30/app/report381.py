"""Render the December 23 case study from its aggregate figures."""
from dash37 import page37,cards,table,sources,money
from pathlib import Path
import sys,json

def render(d):
    a=d['bounds'];base=d['cases']['one'];old=d['cases']['all']
    # This narrative applies to the published sample only.
    if (a['tested']!=141 or abs(a['no_original']+.799116306)>1e-7 or
        abs(base['eligible']-.15)>1e-8 or abs(base['adaptive']+3.02789086)>1e-6 or
        abs(a['deferred']['bound']+.1149957626)>1e-7):
        raise ValueError('case mismatch')
    body=cards([('单炉平台期望',money(base['margin'],2)),('单炉净期望',money(base['fresh']['second']['grid'][0][0][0],2)),
          ('能接正期望第二炉',f"{base['eligible']:.0%}"),('有条件接第二炉后',money(base['adaptive'],2))])
    body+='<p class="sub">四张卡均去掉原先那件 Falak，按首炉仅够配料的余额计算。单位为美元。首炉沿用平台期望最高的十件，未按提现净额重新选料。</p>'
    body+='<h2>第一炉出什么，决定了第二炉能不能做</h2><section><p>12 月 23 日 11:31–11:33 的一次普通保密级采样有 1,793 件候选。去掉原件后，首炉用了 Arabesque 3 件、Clutch 3 件和 Kilowatt 4 件，采购预留后需 $70.54。每种产物按第二笔可匹配订单回款。</p>'
    body+=table(['首炉结果','模型概率','卖后余额约','第二炉平台期望上限','为何接得上或接不上'],[
        ['AK-47 · Consequence of the Jinn','15%','$215.07',money(-.55082409,2),'高价买单只剩 1 件容量，用掉后无正期望配方'],
        ['AWP · Sovereign Flame','15%','$154.85',money(.24407566,2),'可付下一炉 $74.81，余量很薄'],
        ['其余四种产物','70%','$22.22–27.82',money(.6741271,2),'即使最便宜的正期望配方也需至少 $53.67']])
    body+='<p>这里只扣实际产物占用的那一笔买单，再删掉用过的十件材料并重算。若只删材料，第二炉约 +$0.67。若同时为六种产物各扣一份容量，则约 −$0.84。这两个对照均未模拟第一炉实际回款。</p><p>实际只能卖出一种产物。按模型只在 AWP 那条分支接下一炉，整个计划的净期望仅改善约 2.5 美分。报价变化、撤单或交付延迟都可能抹去这点改善。</p></section>'
    body+='<h2>换首炉或加大本金，能不能翻正</h2><section><p>限定同一批材料，每件只用一次，只开平台期望为正的炉。一次入金，不追加，最后一次提现。允许根据上次产物换配方，且乐观地允许买单按原价补回。下表给出净期望的上限，不代表一炉的实际亏损。</p>'
    body+=table(['原件处理','所有炉合计平台增量上限','整段净期望上限','时间成本口径'],[
        ['完全移除','$4.06850',money(a['no_original'],4),'免计占资'],
        ['第一炉使用','$6.09863',money(a['original_first']['bound'],4),'首炉 14 天，若续做再计至少 7 天'],
        ['第一炉不用，之后可用','$6.09863',money(a['deferred']['bound'],4),'同上']])
    body+='<p>把所有 Falak 去掉，最好的平台期望为 −$2.23。将 141 件替代 Falak 分别锁定为唯一一件时，最好仍为 −$0.1362。因此去掉原件后，每个正期望方案至少要用两件替代品。</p><details><summary>为什么上限可以覆盖换配方</summary><p>给稀缺材料分配非负的价值。调高对应材料的成本，在全部可计价且通过磨损检查的配方中重新找最优解。确认没有正值，就能保证每炉期望不超过它消耗的材料价值。每件最多用一次，因此整批的增量也被这些价值之和限制。</p><p>去掉原件后 21 件的分配额合计为 $4.06850，首炉本金至少 $53.66506。即使无占资，退出时也最多得到 0.97515 × (53.66506 + 4.06850) − 0.99 − 1.039 × 53.66506 − 0.35 ≈ −$0.7991。初始本金越大，这个上限越低。</p><p>保留原件时逐一检查系列件数、磨损区间和可支付下一炉的余额分界。上限对手续费和成交价格敏感，尤其是最后一行。若有新增材料、手续费更低、成交价更好或改用其他市场，应重新计算。</p></details></section>'
    body+='''<h2>如果每次都能重新找到同样的机会</h2><section><p>下方是反事实实验。每次都需要全新的等价材料和买单，使用相同的产物分布。每炉结束时，若余额不够，或未遇到同等机会，就停止并提现。起始余额取对应情景下净期望最高的分值，未限制亏损幅度。</p>
<style>select{font:inherit;color:#123d3c;background:white;width:100%;border:1px solid #98b2ad;border-radius:6px;padding:8px}#model{grid-template-columns:repeat(auto-fit,minmax(155px,1fr))}#show b{font-size:23px} #show .tile{padding:14px} #show p{font-weight:600} .neg{color:#9d3619}</style>
<div class="lab" id="model"><label>材料<select id="mode"><option value="one">去掉原件</option><option value="all">原件同等货源也可补</option></select></label>
<label>每炉回款口径<select id="bid"><option value="second">第二笔买单</option><option value="shock">第二笔再跌 2%</option><option value="third">第三笔买单</option></select></label>
<label>最多做几炉<select id="h"><option>2</option><option>3</option><option>4</option><option selected>5</option><option>6</option></select></label>
<label>每次续做找到同等机会的概率<select id="rho"><option>0%</option><option>50%</option><option>70%</option><option>80%</option><option>90%</option><option>95%</option><option selected>100%</option></select></label></div>
<div id="show" aria-live="polite"></div><noscript>去掉原件并每次都补齐，最多五炉时净期望约 +$0.70，亏损概率 65.4%。</noscript>
<p>去掉原件并最多做五炉时，每次找到等价机会的概率须达到约 95.15%，才能在这套模型里回本。即便每次都有，模拟结果仍有约 65.4% 亏损，盈亏中位数约 −$92.61。平均值由少数高回款路径拉高。</p>
<p class="sub">按每次互相独立的假设枚举结果，未用实测补货率。找不到机会时不额外计等待时间。若顺利做满五炉，按每次 7 天和尾款 7 天估计共 42 天。余款能够用于下一次买入是假设。更换报价档位保留相同十件配方，仅重新找起始余额。</p></section>'''
    grid={k:{case:v['grid']for case,v in z['fresh'].items()}for k,z in d['cases'].items()}
    body+='<script>const grid='+json.dumps(grid,separators=(',',':'))+''';
const el=id=>document.getElementById(id);
function render(){
 const [ev,k,n,p,m,t]=grid[el('mode').value][el('bid').value][el('h').selectedIndex][el('rho').selectedIndex];
 const labels=['全程净期望','起始平台余额','平均完成炉数','亏损概率','盈亏中位数','盈亏第 5 百分位'];
 const usd=v=>(v<0?'−':'')+'$'+Math.abs(v).toFixed(2);
 const vals=[usd(ev),usd(k),n.toFixed(2),(100*p).toFixed(1)+'%',usd(m),usd(t)];
 el('show').innerHTML='<div class="grid">'+labels.map((x,i)=>'<div class="tile">'+x+'<b class="'+(vals[i].startsWith('−')?'neg':'pos')+'">'+vals[i]+'</b></div>').join('')+'</div>';
}
document.querySelectorAll('select').forEach(e=>e.onchange=render);render();</script>'''
    body+='<h2>新材料有没有补上缺口</h2><section><p>北京时间 12:03–12:04 和 12:11–12:14 各取一对公开快照。八个分组中，前后样本各有 931,386 和 933,745 件在组内重复出现的材料。后者新增 10,057 件，另有 14,136 件降价。新增指首次进入这组对照，不能推定刚刚上架。</p>'
    body+=table(['先定条件，再查后续样本','冻结条件数','固定材料仍在','达到原定价格门槛'],[['固定九件，补一件','3,511','1,931','0'],['固定八件，补两件','6,529','4,524','0']])
    body+='<p>条件之间共享原料。单件补位中有 2,154 件新增或降价材料符合系列和磨损范围，仍没达到目标价格。门槛要求扣完整成本、回款再跌 2% 后，净期望至少 $1。双件只测两件都来自新增或降价池的情况。公开报价无法验证实际买家或第二笔，不能据此估计日频。</p></section>'
    body+='<h2>下一次核验</h2><section><p>在同一个 74 轮文件中，对相邻两轮间隔不超过 30 分钟的候选，先核验上一轮的原配方，再扣掉用过的物品和预留的买单。分别记录新材料、更低价格、重复亮灯以及可独立配料的次数。一天的数据只能说明当天的可见性。要评估回款，仍要等材料可用后重看买单。</p><p>本页以 3% 采购预留、2% 卖费、3% 回款折让、1% 换汇损耗及年化 5% 单利计算。其余通道假设见下方。未含税费，未验证实际成交和账户适用费率。</p></section>'+sources()
    return page37('赚到的余额，能接着做下一炉吗？','2026 年 12 月 23 日　·　单次逐笔观测与公开市场对照　·　固定库存下，换首炉仍未覆盖费用',body).replace('3.7　　 研究记录','3.8.1　　 资金循环')
if __name__=='__main__':
    with Path(sys.argv[2]).open('x',encoding='utf8')as f:f.write(render(json.loads(Path(sys.argv[1]).read_text(encoding='utf8'))))
