"""Render the public 3.10 evidence and an entirely local stress experiment."""
from dash37 import page37,table,cards,sources,money
from pathlib import Path
import json,sys
from html import escape
def clock(x):return '–'.join(x['meta']['times'])
def render(d):
    panels=d['panels'];tests=d['tests'];caps=d['capacity'];end=panels[-1];pair=end['pair']
    rows=[];presets=[];choices=''
    for j,v in enumerate(panels):
        x=v['pair'];k=caps[v['meta']['s']]
        assert x['ev']['lean']<=k['joint']+1e-8 and x['fallback5']<=k['at5']+1e-8
        assert k['minimum']==k['observed'] and k['at5']<0
        rows.append([clock(v),f"{v['meta']['inventory']:,}",money(v['single']),money(x['ev']['lean']),f"{x['same']:.1%}",
            money(x['fallback5']),k['minimum'],money(k['at5']),money(v['bound']['card'])])
        presets.append([x['ev']['lean'],x['exposed'],x['gross']*.9506*.98*.99,x['ev']['card'],x['breakPct']])
        choices+=f'<option value="{j}"'+(' selected' if j==len(panels)-1 else '')+'>'+clock(v)+'</option>'
    body=cards([('标准成本转正','0 / 88'),('末组两炉低费',money(pair['ev']['lean'],3)),('重复品降价 5%',money(pair['fallback5'],3)),('末组标准成本',money(pair['ev']['card'],2))])
    body+='''<section><h2 style="margin-top:0">两炉分开配，仍在争用同一批买单</h2>
    <p>两炉用了 20 件不同材料，每炉都有 6 件 Prisma 2。按独立抽取，两炉撞上同款同磨损档的概率为 21%，其中 18 个百分点来自子弹皇后和玩家二号。只在撞款时让第二件少卖 3.84% 左右，就足以吃掉末组的全部低费净期望。</p>
    <p><b>换配方能绕开吗？</b> 即使只让这两款撞款时的第二件降价 5%，在两炉各自原本都为正、同组配料且不重用材料的条件下，11 组的合计上界仍全部为负。5% 是压力假设，实际让价要看逐笔余量和价差。</p>
    <p>11 组入选材料共出现 @SIG 个不同的名称与精确磨损组合，@INT 个每次都出现。对最近三组做逐件映射，起始 20 件在后两组都还在。同一批存货多次被看见，无法当作多次机会。</p></section>'''.replace('@SIG',str(d['signatures'])).replace('@INT',str(d['intersection']))
    body+='<h2>01　第二件能少卖多少</h2><section><label>配对快照　<select id="panel">'+choices+'''</select></label>
    <p><label for="drop">仅撞款时第二件降价　<b id="pct">5.00%</b></label><br><input type="range" min="0" max="15" value="5" step=".05" id="drop" style="width:min(100%,520px);accent-color:#176653"></p>
    <label>额外扣回款 %　<input id="outside" type="number" min="0" max="100" step=".1" value="0"></label>
    <label>两炉合计固定费 $　<input id="flat" type="number" min="0" step=".01" value="0"></label>
    <p><button type="button" id="reset">无额外折损</button> <button type="button" id="test">撞款降 5%</button> <button type="button" id="fee">另扣 0.5% 和 $0.50</button></p>
    <div id="result" aria-live="polite">启用浏览器脚本后可调整。</div><p>固定每个时点已选出的两炉，所有同款同磨损档均计入撞款。滑块不重新配料。额外比例按折损后的净回款计算。下表的“重配上界”则只计两款核心产物的撞款损失。</p></section>
    <script>
    const points=DATA, el=id=>document.getElementById(id), dd=el('drop'), oo=el('outside'), ff=el('flat');
    function update(){
      const [net,exposed,receipt,base,cut]=points[+el('panel').value],x=+dd.value/100,y=+oo.value/100,z=+ff.value;
      el('pct').textContent=(100*x).toFixed(2)+'%';
      if(!oo.value||!ff.value||![y,z].every(Number.isFinite)||y>1||y<0||z<0){el('result').textContent='请填写 0 到 100 的比例和非负金额。';return}
      const v=net-exposed*x-(receipt-exposed*x)*y-z;
      el('result').innerHTML='两炉合计净期望　<strong style="color:'+(v>0?'#befae4':'#ffba9a')+'">'+(v>=0?'+':'−')+'$'+Math.abs(v).toFixed(4)+'</strong>　·　无额外费用时的撞款降价临界值 '+cut.toFixed(2)+'%';
    }
    function setAll(a,b,c){dd.value=a;oo.value=b;ff.value=c;update()}
    for(const f of [dd,oo,ff,el('panel')])f.oninput=update;
    el('reset').onclick=()=>setAll(0,0,0);el('test').onclick=()=>setAll(5,0,0);el('fee').onclick=()=>setAll(0,.5,.50);update();
    </script>'''.replace('DATA',json.dumps(presets))
    body+='<h2>02　最后一组的两炉材料</h2><section>'+table(['炉','系列构成','挂牌 $','低费净期望 $','单独结算标准 $','低费亏损概率'],
       [[j+1,escape(v['label']),f"{v['ask']:.3f}",money(v['ev']),money(v['single']),f"{v['loss']:.1%}"]for j,v in enumerate(end['portfolio'])])
    body+=f'''<p>挂牌合计 ${pair['ask']:.3f}，预计毛回款 ${pair['gross']:.3f}。合并结算只收一次固定费。无撞款折价时两炉合计亏损概率为 {pair['loss']['0']:.1%}，撞款降价 10% 时为 {pair['loss']['10']:.1%}。单炉亏损概率由各产物净值加权，不能从净期望推断。</p>'''
    body+=table(['两炉产出相同的市场名称','两炉同时命中'],[[escape(n),f"{w:.2%}"]for n,w in sorted(pair['common'].items(),key=lambda kv:-kv[1])])+'</section>'
    body+='<h2>03　11 组公开快照的复算</h2><section>'+table(['北京时间','稳定材料行','低费单炉','低费两炉','撞款概率','撞款降 5%','Prisma 2 最少件数','重配上界 5%','标准单炉上界'],rows)
    body+='''<p>每组含两次材料观测。11 组都只有 StatTrak 保密级出现低费正数。单炉和两炉分别搜索，列出经过逐件复价的示例，未声明全局最优。最少件数指在该组内维持单炉低费正数所需的 Prisma 2 数量。每个炉子的其他系列均可变化。</p>
    <p>12:57 组先按简单方法拿走一炉后，剩余材料的净期望上界为 −$0.137。改为同时配两炉，可以做到 +$0.076 和 +$0.082。这个改进只存在于低费且允许按同价卖第二件的情景。</p>
    <p>逐组限制每系列最多六件，所有产物有报价且按假设折损后逐件至少 $12。排除 Arabesque 整个系列以及可能产出 Tec-9 的系列。按系列件数分配概率，系列内等概率。归一化平均磨损映射到产物区间，距离分界不超过 0.0005 的情形不纳入。</p></section>'''
    body+='<h2>04　补料有没有用</h2><section><p>7 次材料对照各检查 8 类，允许全炉重配且恰有指定件数初见或降价。初见也可能是重新上架。降价相对指定对照组，未计作独立成交。各列为符合模型的时间与类别数。</p>'
    body+=table(['变动件数','样本数','标准成本转正','标准净期望上界 $','低费转正','低费初筛漏掉'],[[k,tests['new'+str(k)]['cases'],tests['new'+str(k)]['positive'],money(tests['new'+str(k)]['bound']),r['positive'],r['positive']-r.get('probePositive',r['positive'])]for k in range(1,5)for r in [tests['cheap'+str(k)]]])
    r=next(v['extra']['cheap2']for v in d['refined']if 'cheap2'in v['extra'])
    body+=f'''<p>补查发现一例换入两件的组合。{escape(r['label'])}，挂牌 ${r['ask']:.3f}。低费 {money(r['ev'])}，标准成本 {money(r['card'])}。这类差距说明需要在第一轮筛选后对跨磨损边界的组合做离散复核。</p>'''
    idx={v['meta']['s']:v['meta']['times'][0]for v in panels}
    body+='<h3>更严格的补位测试</h3><p>固定对照组标准方案里的 10−k 件，再换入 k 件初见或降价的其他材料。表中为 StatTrak 保密级初筛可配示例的净期望。初见与降价数量按八类合计。“两炉留存”另行跟踪原有两炉的 20 件。</p>'+table(['对照 → 本组','初见','降价','两炉留存','换 1 件','换 2 件','换 3 件','换 4 件'],[[idx[x['start']]+' → '+idx[x['end']],x['fresh'],x['cuts'],x['retained'],*[money(x['fixed']['new'+str(k)]['ev'])for k in range(1,5)]]for x in d['changes']])+'</section>'
    body+='<h2>05　成本与证据边界</h2><section>'+table(['模型','88 组中正数','末组两炉合计','单炉最高上界'],[[name,tests[k]['positive'],money(pair['ev'][k]),money(tests[k]['bound'])] for name,k in [('标准','card'),('入金改为 1.5%','bank'),('低费','lean'),('低费再扣 0.5% 和 $0.50','friction')]])
    body+='''<p>各模型均加 3% 材料预算、卖费 2%、回款折让 3%、额外压力 2% 以及年率 5% 占资 14 天。标准再计入金 3.9% 加 $0.35、提现 1.5% 加 $1、换汇 1%。低费假定零入金费用、提现 1%、无其他固定费和汇兑损失，未验证个人通道可用性。上界允许放松部分约束，负数可排除该模型内的正数，正数不保证能配出来。</p>
    <p>两炉共用一次结算，即使按最有利的单炉上界算两次再返还一笔固定费，标准成本上界也仅为 −$5.557。低费再扣 0.5% 和 $0.50 的两炉上界为 −$0.226。两个上界都没有扣撞款让价。税费、交付、提现及撤回未实测。</p>
    <p>截至 2026 年 12 月 23 日。公开挂单和买价有最多 110 秒时差，配对取较高材料价和两次公开最高报价与可见最低挂牌中的最低值。公开买价仅作代理。部分组复用同一报价时间，无法推算补单速度。最后三组材料观测跨度约九分钟。尚未计入用户 74 轮和七轮逐笔报告。</p>
    <p>联合上界先筛出可能使单炉转正的材料和磨损区间，再按 Prisma 2 件数拆分。对 444 种区间与件数的配对，用整数复算线性规划给出的乘子，每件至多选一次，仅扣两款核心产物重复时的让价。该重配上界仅适用于两炉原先均为正数、同组同时配料且抽取独立的情形。不同时间接力或囤货等情况未覆盖。</p></section>'''
    return page37('两炉配得出，第二件卖得掉吗？','2026 年 12 月 23 日　·　跨系列补料、共同产物与净期望　·　公开快照模拟',body+sources()).replace('3.7　　 研究记录','3.10　　 联合配料')
if __name__=='__main__':
    Path(sys.argv[2]).write_text(render(json.loads(Path(sys.argv[1]).read_text(encoding='utf8'))),encoding='utf8')
