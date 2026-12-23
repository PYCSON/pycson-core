from cost37 import *
CSS=(ROOT/'theme37.css').read_text(encoding='utf8')+"""
b{font-variant-numeric:tabular-nums}a{color:#146659}section>div,details>div{overflow:auto}
input[type=number]{padding:7px;border:1px solid #98b2ad;width:110px;font-size:16px;color:#153c3b;border-radius:5px}
.lab{display:grid;grid-template-columns:repeat(auto-fill,minmax(156px,1fr));gap:6px 10px}
.lab label{font-size:14px;margin:0}.lab input{display:block;margin-top:4px}button{padding:9px 14px;background:#176653;color:white;border-radius:6px;font:inherit;border:none;cursor:pointer}em{font-style:normal}
"""
def page37(title,sub,body):
    return f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';script-src 'unsafe-inline';base-uri 'none';form-action 'none'"><title>{escape(title)}</title><style>{CSS}</style><main><header><small>PYCSON　 /　 3.7　　 研究记录　 ·　 USD</small><h1>{escape(title)}</h1><p>{escape(sub)}</p></header>{body}<footer>本地离线报告　·　北京时间　·　未购买、未出售　·　概率模型未经实际成交校准</footer></main></html>"""
def money(v,d=4):
    if v is None:return '—'
    return f'<span class="{"pos" if v>0 else "neg"}">{v:+.{d}f}</span>'
def cards(pairs):
    return '<div class="grid">'+''.join(f'<div class="tile">{k}<b>{v}</b></div>'for k,v in pairs)+'</div>'
def calculator(ask,gross,source):
    # All interpolated data are trusted constants, escaped strings or normalized numeric values.
    spec=[('ask','十件挂牌合计',ask),('gross','毛回款期望',gross),('sale','卖费 %',2),('up','材料加价 %',3),('slip','回款折让 %',3),('extra','每炉其他成本',0),('capital','入账本金',max(5,round(ask*1.03+1e-9,6))),('n','计划炉数',1),('deposit','入金费 %',3.9),('fixed','单次入金固定费',.35),('out','提现费 %',1.5),('wire','提现网络费',1),('fx','换汇损耗 %',0),('apr','资金年成本 %',0),('days','占用天数',14),('floorin','入金最低金额',5),('floorout','提现最低金额',12),('wait','每炉等待天数',7)]
    fields=''.join(f'<label>{s}<input id="{k}" value="{float(v):.9g}" min="0" type="number" step="any"></label>' for k,s,v in spec)
    return '<section><h3>改成自己的费用</h3><p>'+escape(source)+'</p><p class="sub">一次入金、多炉等额投入、最后一次性提现。每炉等待天数用于估计串行周转。若增加炉数，请按计划调整总占用天数。此处固定配方，不会随参数重搜。</p><div class="lab">'+fields+'''</div><p><button id="reset">还原示例</button></p><div id="result" aria-live="polite">启用浏览器脚本后可调整计算。</div>
    <p class="sub">每炉平台期望 = 毛回款 × (1−卖费) × (1−回款折让) − 挂牌 × (1+加价) − 其他成本。提现前余额 = 本金 + 炉数 × 每炉平台期望。扣除提现比例费和固定费，再折算换汇，最后扣入金实付和单利占用成本。按入账本金另付入金费。默认 1 美元网络费、两个 3% 缓冲及 0 换汇均为假设。税费和未列成本请另填。最低限额按期望余额粗筛，实际每种产物须分开核验。</p></section>
<script>
const el=id=>document.getElementById(id),fields=[...document.querySelectorAll('input')],out=el('result');
function recalc(){
 const v=Object.fromEntries(fields.map(f=>[f.id,Number(f.value)]));
 if(fields.some(f=>!f.value.trim()||!Number.isFinite(v[f.id])||v[f.id]<0||v[f.id]>1e8)||['sale','slip','out','fx'].some(k=>v[k]>=100)||v.n<1||!Number.isInteger(v.n)||v.wait<7||v.days<7||v.ask<=0){out.textContent='请填写非负数。炉数须为正整数，保护期至少 7 天，折扣与扣费低于 100%。';return}
 const cost=v.ask*(1+v.up/100)+v.extra,net=(1-v.sale/100)*(1-v.slip/100),m=v.gross*net-cost,K=v.capital,
 bal=K+v.n*m,entry=(K*(1+v.deposit/100)+v.fixed)*(1+v.apr/100*v.days/365),factor=(1-v.out/100)*(1-v.fx/100),
 ev=bal*factor-v.wire*(1-v.fx/100)-entry,req=(entry+v.wire*(1-v.fx/100)-K*factor)/v.n/factor,
 cap=(v.gross*net-v.extra-req)/(1+v.up/100),target=(req+cost)/net,fmt=z=>z.toFixed(5);
 const w=[];
 if(K+1e-8<Math.max(cost,v.floorin))w.push('本金不足首炉或不满足入金门槛');
 if(bal<v.floorout||bal*factor<=v.wire*(1-v.fx/100))w.push('平均余额不足以按此路径提现');
 if(K+1e-8<cost*v.n)w.push('依赖回款再投入，连续亏损可能中断');
 if(v.days<v.wait*v.n+7)w.push('串行循环加末次冻结至少需 '+(v.wait*v.n+7)+' 天，当前天数只适合另核并行场景');
 if(v.n>1)w.push('假设每炉可获得独立同价材料和足量买单，尚未验证');
 out.innerHTML='平台每炉 <strong>'+fmt(m)+'</strong>　整批净值差 <strong>'+fmt(ev)+'</strong><br>单炉保本需毛回款 '+fmt(target)+'　或十件合计不高于 '+fmt(cap)+'<br>可并行预付 '+Math.floor((K+1e-8)/cost)+' 炉　·　平均提现前余额 '+fmt(bal)+'<br>'+w.join('。');
}
fields.forEach(f=>f.addEventListener('input',recalc));el('reset').addEventListener('click',()=>{fields.forEach(f=>f.value=f.defaultValue);recalc()});recalc();
</script>'''
def sources():
    links=[('平台卖费','https://waxpeer.com/faq/fees-sell'),('入金费','https://faq.waxpeer.com/faq/fees-deposit'),('提现费','https://faq.waxpeer.com/faq/fees-withdraw'),('冻结余额','https://waxpeer.com/faq/hold-balance'),('Steam 交易保护','https://help.steampowered.com/en/faqs/view/365F-4BEE-2AE2-7BDD'),('合同规则','https://help.steampowered.com/en/faqs/view/0151-608B-BCAA-D7D5'),('价格快照','https://docs.waxpeer.com/api/buy-items/prices-snapshot'),('最高报价','https://docs.waxpeer.com/api/buy-order/buy-orders-snapshot'),('逐笔买单','https://docs.waxpeer.com/api/buy-order/buy-orders-v2')]
    return '<section><h3>费率与时间依据</h3><p>Waxpeer 手机应用连接时卖费为 2%，未连接时为 6%。算例按卡入金 3.9% + $0.35、提现 1.5% + 假设 $1 网络费。所选账户的通道、最低额、到账净额和汇率应按实际结算页替换。</p><p>交易收到的材料在 7 天保护期内不能消耗。按最后一件到货后再等 7 天估计。实际出售后余额通常再锁 7 天，偶尔更长。冻结期间可受条件限制地用于 CS2 购买，可能发生撤回。未实测交付、成交等待和撤回损失。</p><p>'+'　'.join(f'<a href="{u}" rel="noreferrer">{k}</a>'for k,u in links)+'</p></section>'
