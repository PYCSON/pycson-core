"""Generate the standalone 3.11 experiment report from a public aggregate."""
from dash37 import page37,cards,money,table,sources
from pathlib import Path
from datetime import datetime,timezone,timedelta
from html import escape
import json,sys,math

def clock(t):
    return datetime.fromisoformat(t).astimezone(timezone(timedelta(hours=8))).strftime('%H:%M:%S')
def costlab(target,alt):
    return '''<h2>把报价改成你看到的数</h2><section class="calc"><p>两组示例均排除 Prisma 2。更改材料价格和预期回款，观察哪一边对利润影响更大。默认的 2% 压力折让已经扣过，下面的额外跌幅在此基础上叠加。</p>
    <div class="lab"><label>组合<select id="route"><option value="0">危险地带 5 ＋ 画廊 5</option><option value="1">危险地带 4 ＋ 画廊 6</option></select></label>
    <label>十件原价合计 $<input id="ask" min="0.001" step="0.001" type="number"></label>
    <label>期望毛回款 $<input id="gross" min="0" step="0.001" type="number"></label>
    <label>材料再降 %<input id="disc" min="0" max="100" step="0.05" type="number" value="0"></label>
    <label>回款再降 %<input id="loss" min="0" max="100" step="0.5" type="number" value="0"></label></div>
    <p><button id="reset">恢复原价</button> <button id="demo">模拟整炉降 10.25%</button></p>
    <div id="result" role="status" aria-live="polite"></div><p>本计算器只处理总价和回款。修改后不重新核验磨损、单款提现门槛、买单数量或实际可得性。总价上限向下取至千分之一美元。</p></section>
    <script>
    const el=id=>document.getElementById(id), ref=DATA311, fields=['ask','gross','disc','loss'];
    const carry=1+.05*14/365,A=1.03*1.039*carry,R=.98*.97*.985*.99*.98,K=.35*carry+.99;
    function recalc(){
      const [ask,gross,d,loss]=fields.map(k=>Number(el(k).value)),out=el('result');
      if(fields.some(k=>el(k).value.trim()===''||!Number.isFinite(+el(k).value)||+el(k).value<0||+el(k).value>1e8)||ask<=0||d>100||loss>100){out.textContent='请填写有效金额和 0 至 100 之间的百分数。';return}
      const price=ask*(1-d/100),rev=gross*R*(1-loss/100),gap=1.039*carry-.985*.99;
      const ev=rev-A*price-K-gap*Math.max(0,5-price*1.03);
      function limit(target){
        let v=rev-K-target,top=v/A;
        if(top*1.03<5)top=(v-gap*5)/(A-1.03*gap);
        return top<0?'免费仍不足':'$'+(Math.floor(top*1000)/1000).toFixed(3)
      }
      out.textContent='净期望 '+(ev<0?'−':'+')+'$'+Math.abs(ev).toFixed(4)+'　·　保本总价 '+limit(0)+'　·　留 $1 上限 '+limit(1);
    }
    function reset(){[el('ask').value,el('gross').value]=ref[+el('route').value];el('disc').value=el('loss').value=0;recalc()}
    fields.forEach(k=>el(k).oninput=recalc);el('route').onchange=el('reset').onclick=reset;
    el('demo').onclick=()=>{el('disc').value=10.25;recalc()};reset();
    </script>'''.replace('DATA311',json.dumps([[p['ask'],p['gross']]for p in [target,alt]]))

def render(d):
    panels=d['panels'][:-1];u=d['panels'][-1];f=d['follow'];z=d['target'];g=d['goal'];sh=d['shock']
    dates={x['meta']['panel']:clock(x['meta']['times'][0])for x in panels}
    top=lambda k:max((x['best'][k]for x in panels),key=lambda t:t['ev'])
    ub=lambda k:max(x['bounds'][k]for x in panels)
    pos=[x for x in sh if x['goal']==0];goal=[x for x in sh if x['goal']==1]
    slots=[v for t in f for v in t['slots'].values()]
    assert ub('std6')<0 and ub('d500')<0 and max(x['pooled']for x in panels)<0
    assert len(pos)==10 and len(goal)==8 and min(x['bps']for x in pos)==1600
    assert len(slots)==108 and max(x['upper']for x in slots)<0
    alt=g['end311']['extra']
    body='''<style>select{display:block;max-width:100%;padding:9px 4px;color:#133b3a;border:1px solid #95b5ae;border-radius:5px;background:white;font:inherit}#result{font-weight:700;padding:15px;border-radius:8px;color:#104c43;background:#def1e8}details summary{cursor:pointer}.calc button+button{background:#285069}.calc .lab{grid-template-columns:repeat(auto-fit,minmax(165px,1fr))}th{position:static}</style>'''
    body+=cards([('标准成本转正','0 / 112'),('零 Prisma 2 实配',money(top('std0')['ev'],3)),('零 Prisma 2 上界',money(ub('std0'),3)),('低费最少依赖','3–5 件')])
    body+='''<section><h3>本轮决定　保留监测，暂不投入资金</h3><p>排除 Arabesque 全系列以及会产出 Tec-9 的系列，再完全移除 Prisma 2，按当前成本没有找到能赚钱的混搭。即使允许 Prisma 2 用到六件，公开样本也没有转正。下表中实配指数据中确实能选出的十件，未发生成交。上界允许放宽部分限制，所以一般高于实配。两者之差表示还有多少改进空间。</p>'''
    body+=table(['Prisma 2 上限','已找到的十件组合','挂牌合计 $','单炉净期望 $','本组最高上界 $'],[[k,escape(top(t)['label']),f"{top(t)['ask']:.3f}",money(top(t)['ev']),money(ub(t))]for k,t in [(6,'std6'),(2,'std2'),(0,'std0')]])
    body+=f'''<p>完全排除 Prisma 2 时，距离最优还差不超过约 ${ub("std0")-top("std0")["ev"]:.4f}。这只衡量给定模型下算法还能改善多少，没有覆盖后续价格变动、漏采系列或交易规则误差。按低费模型，14 组里有 3 组至少需要 3 件 Prisma 2、6 组需要 4 件、5 组需要 5 件，最新三组均需 5 件。</p></section>'''
    body+='<h2>补进便宜材料，离赚钱还有多远</h2><section><p>9 次前后对照覆盖八类材料，共 72 个组合。“变动”指与指定前一组相比初次见到或挂牌更便宜。先保留实际报价，再模拟只让这些材料额外降价，允许十件全部重配。未变动的材料按原价。目标为完全移除 Prisma 2。</p>'
    steps=[10,15,16,17,18,19,20]
    body+=table(['仅变动材料额外降价','出现正期望的组数 / 72','净期望超过 $1 的组数 / 72'],[[str(b)+'%',sum(x['bps']<=100*b for x in pos),sum(x['bps']<=100*b for x in goal)]for b in steps])
    body+='''<p>按 0.5 个百分点细查，最早转正要额外降 16%，首次超过 $1 需降 17%。10 个可转正分组在各自首次转正时，都有能复核的 9 或 10 件变动材料示例。换个别材料很难达到这些条件。相邻观察大量重叠，分组数量不能折算成每日盈利次数。</p></section>'''
    body+='<details><summary>查看首次转正的分组与配料</summary>'+table(['起始时间','类别','额外降价','变动件数','原价净期望','模拟后','配方'],[[dates[x['panel']],x['group'],f"{x['bps']/100:g}%",x['count'],money(x['ev'],3),money(x['after'],3),escape(x['label'])]for x in sorted(pos,key=lambda a:(dates[a['panel']],a['group']))])+'</details>'
    body+=f'''<h2>若十件一起降价</h2><section><p>假设所有挂牌同步便宜、产物回款不动。即使降 5%，14 组所有类别的最高上界仍为 {money(ub('d500'))}。按每 0.5 个百分点检查，最早转正的一组要降 8%。降到 10% 时也只有最早三组的普通保密级能超过 $1。</p><p>最新三组能找到危险地带 4 件加画廊 6 件的 StatTrak 保密级组合，原料合计 ${alt['ask']:.3f}，降 8.5% 有约 +$0.0682 的示例。为超过 $1 再按每 0.05 个百分点复算，10.20% 仍不够，10.25% 有 {money(alt['ev'])}。接近临界值时，轻微回款下跌就能抵消多出来的利润。</p><p>末组这十件是 StatTrak™ 战痕累累的 UMP-45 | Neo-Noir 五件、MP5-SD | Phosphor 四件、P250 | Epicenter 一件。对应四款产物与下方 5 ＋ 5 相同，AK、AWP 各占 20%，Glock、M4A1-S 各占 30%。原价净期望 −$4.5143。回款不变时，保本总价最多 $46.069，要留 $1 最多 $45.137。</p></section>'''
    body+=costlab(z,alt)
    body+='<h2>固定十件，再看是否真能补位</h2><section><p>13:57 前已记录第一组的配方摘要。单独跟踪 5 件 StatTrak™ UMP-45 | Neo-Noir 和 5 件 StatTrak™ MP5-SD | Phosphor，均为战痕累累。它是预先选定的折扣观察组合，与上面的 4 ＋ 6 分开计。三次配对观察都能追踪到同样十件，挂牌合计 $50.487，期望毛回款 $56.07025，计费后为 −$4.5376。要留 $1，总价最多 $45.322。</p>'
    body+=table(['产物','假设概率','公开报价 $','该结果净值 $'],[[escape(n),f'{p:.0%}',f'{v/1000:.3f}',money(v/1000*d['cost']['R']-z['ask']*d['cost']['A']-d['cost']['FIX'])]for n,p,v in z['outcomes']])
    body+='<h3>换入其他初见或降价材料后的单炉上界</h3>'+table(['观察起点 → 复查起点','仍在','保留原配方净值','换 1 件','换 2 件','换 3 件','换 4 件'],[[dates[x['first']]+' → '+dates[x['second']],x['kept'],money(x['same']['ev'],3),*[money(x['slots'][str(k)]['upper'],3)for k in range(1,5)]]for x in f if x['anchor']=='d1000'])
    body+='<p>八类各自保留一组实配，加上这组 5 ＋ 5，在三个前后区间共对照 27 次。每次分别替换一至四件，108 个替换问题的上界全为负。允许换系列。13:54 至 14:01 的直接对照和两个较短区间共享观察，不能当成三次独立重复。</p></section>'
    body+=f'''<h2>多炉合并收费能挽回多少</h2><section><p>零 Prisma 2，允许每炉用满同系列，取消单产物 $12 门槛，假设买方容量无限。每件材料只能分给一炉，所有本金一次到齐，全部回款只扣一份固定费。14 组中，最有利的一组在固定费前整批贡献最多 ${max(x['pooled']for x in panels)+d['cost']['FIX']:.4f}，仍低于固定费 ${d['cost']['FIX']:.4f}。</p><p>进一步把最新三组跨时间合并，得到 {u['meta']['count']:,} 件去重材料，105 件中途消失后又出现的材料只计一次。材料逐件取最低价，产物逐款取最高报价，甚至不要求买卖同时存在。非空整批净期望的上界仍为 {money(u['pooled'])}。这个假设未模拟循环投资、后续补货或无限期等价成交。</p></section>'''
    body+='<h2>逐次观察 · 2026 年 12 月 23 日</h2><section>每一行由两次公开读取配对。初见与降价相对于指定基准。最初三次对照都以第一组为基准，此后同一批内以上一次为基准。'+table(['配对开始','结束','材料记录','初见 / 降价','低费最少件数','不含 Prisma 2 上界','整批上界','整炉转正额外降价'],[[dates[x['meta']['panel']],clock(x['meta']['times'][1]),f"{x['meta']['rows']:,}",f"{x['meta']['new']:,} / {x['meta']['cuts']:,}" if 'new'in x['meta']else '—',x['lean'],money(x['bounds']['std0'],3),money(x['pooled'],3),f"{min(x['discounts'].values())/100:g}%"]for x in panels])+'</section>'
    body+='''<details open><summary>口径与限制</summary><p>14 组横跨不足三小时，前期留存 11 组，本次新增 3 组。八类包括普通消费、工业、军规、受限、保密及 StatTrak 军规、受限、保密。累计 13,086,781 条配对材料记录包含重复观察，之后仍需按系列、磨损、报价可用性过滤。</p><p>材料须两次可见并按较高挂牌计。公开报价取两次最高买单与最低挂牌的保守值，缺报价或无法覆盖所有产物的组合不计。公开价格无法核实逐单限制、本人订单和第二、第三笔深度。按各系列材料件数加权，系列内产物等概率，采用归一化磨损，距品质边界须大于 0.0005。单炉各系列最多六件，各结果按卖费和两次折让后至少 $12。</p><p>标准模型按材料多付 3%，入金 3.9% 加 $0.35，最低入金 $5，以年率 5% 占用 14 天。卖费 2%，回款折让 3%，再压 2%，提现 1.5% 加 $1，换汇 1%。低费假设取消入金和固定费用、换汇，提现按 1%。税费、等待时间超支、撤回风险和账户实际费率未测。</p><p>3.9 七轮文件需另行导入。3.11 离线复核以第二笔为基准，并用第三笔检查压力。七轮无法证明长期盈利。</p></details>'''
    return page37('不靠 Prisma 2，材料要多便宜？','14 组配对快照　·　8 类材料　·　9 次前后对照　·　2026 年 12 月 23 日',body+sources()).replace('3.7　　 研究记录','3.11　　 跨系列补料')
if __name__=='__main__':
    src,out=map(Path,sys.argv[1:])
    out.write_text(render(json.loads(src.read_text(encoding='utf8'))),encoding='utf8')
