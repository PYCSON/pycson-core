"""Review the user's own single-session input without merging asset identities."""
from inventory312 import *
def local313(analysis):
    hist,_=analysis
    times=[stamp(h['s']['end'])for h in hist]
    elapsed=(times[-1]-times[0]).total_seconds()/3600
    third=[];confirmed=0;rows=[]
    for i,h in enumerate(hist,1):
        z=h['caps'][0]['best']or{}
        a=z.get('extra');b=z.get('thirdStress')
        if b is not None:third.append(b)
        if h['confirmation']:confirmed+=1
        rows.append([i,money(a),money(b),'达标'if strong(z or None)else '未达标','有'if h['confirmation']else '—'])
    body='<h2>本次报告 · 独立配方</h2><section>排除 Arabesque、可产出 Tec-9 的系列和 Prisma 2。按第二笔筛出当轮候选，再用同一配方查看第三笔。缺价留空。七轮短测和七天库存是两种实验。'
    body+=cards([('覆盖时长',f'{elapsed:.2f} 小时'),('第三笔有价',f'{len(third)} / {len(hist)}'),('第三笔为正',sum(x>0 for x in third)),('前轮候选确认',confirmed)])
    body+=table(['轮次','第二笔','第三笔','当轮门槛','前轮配方复核通过'],rows)
    body+='<p>同一候选在多轮反复出现，不能按轮数推算每天能成交多少炉。请用随包的比价页单独记录新平台报价。</p></section>'
    return local312(analysis).replace('</header>','</header>'+body).replace('3.12　　 采购时机','3.13　　 独立路线与库存')
