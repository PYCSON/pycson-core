"""Cost and dependency diagnostics for the latest ordinary classified sample.
Read an already anonymized report on disk. No network."""
from run38 import *
import run37
def prof(a,b,rate=39,rank=1):
    q=Quotes(b,rank,False)
    if len(a)<10:return None
    mul=F(103,100)*(1+F(rate,1000))*CARRY
    r=solve(list(a.values()),q,up=math.floor((mul-1)*10**6),down=math.floor((1-R)*10**6),guard=500,nodes=95000,regional_limit=40000)
    if not r['best']:return None
    t=[a[i['asset']]for i in r['best']['inputs']]
    v=report(t,q)
    v['net']=v['ev']+(.039-rate/1000)*float(CARRY)*max(1.03*v['ask'],5)
    v['ub']=r['upper_usd']-float(FIX)
    v['status']=r['status']
    return v
def recent(z):
    a=z['active'];s=z['s'];b=s['books']
    if s['mode']!='Cla_Normal':return ''
    n=sum(len(v['orders'])+len(v['unknown_quotes'])for v in b.values())
    anon=sum(len(v['unknown_quotes'])for v in b.values())
    k=sum(i in a for i in s['fixed']['cash'])
    body='<h2>最新一轮　关键材料与费用拆解</h2><section><p>%s　·　冻结原料仍在 %d / 10 件。双次核验的 %d 条买单中 %d 条匿名。每格都在该轮原始材料内重新选十件，不扣前轮模拟占用。各格不能相加。</p>'%(when(s['end']),k,n,anon)
    costs=[];legs=[];rr=[];cache={};methods=[]
    for pol,label in [('all','允许原件'),('one','去掉原件'),('line','去掉全部 Falak'),('away','去掉 Arabesque')]:
        u={i:x for i,x in a.items()if safe(x,pol)}
        key=tuple(sorted(u))
        if key not in cache:
            cash=[prof(u,b,rate=r)for r in (0,10,15,20,39)]
            tiers=[prof(u,b,rank=0),cash[-1],prof(u,b,rank=2)]
            p=optimize(u,b,'app')['plan']
            cache[key]=(cash,tiers,p)
        cash,tiers,p=cache[key]
        methods.extend(x['status']for x in cash+tiers if x)
        costs.append([label]+[money(x and x['net'])for x in cash])
        legs.append([label,len(u),money(p and p['ev']['app']),money(p and p['ev']['third']),f"{p['loss']:.0%}" if p else '—',money(p and val(p['g'][1],p['ask']))])
        rr.append([label]+[money(x and x['net'])for x in tiers]+[escape(tiers[1]['label'])if tiers[1]else '—'])
    body+='<h3>只看平台余额</h3><p>扣 2% 卖费和 3% 采购预留。第三笔、亏损概率和最后一列都沿用平台第二笔选出的同十件。最后一列按 3.8 全成本情景重算。</p>'
    body+=table(['材料范围','件数','第二笔','同配方第三笔','平台亏损概率','同配方全成本'],legs)
    body+='<h3>每个盘口重新配料</h3><p>保留全部费用，每种产物按第几条匹配订单回款。同一轮的深度不能用来推断补单时间。</p>'
    body+=table(['材料范围','第一笔','第二笔','第三笔','第二笔组合'],rr)
    body+='<h3>如果入金费下降</h3><p>仅改入金比例费。保留 $0.35 和其他所有费用，第二笔计价。最低一档是反事实对照，实际通道费率另核。</p>'
    body+=table(['材料范围','0%','1%','1.5%','2%','3.9%'],costs)
    body+='<p>缺价或可选材料不足时显示横线。'+('存在达到节点上限的搜索。'if 'NODE_LIMIT'in methods else '有结果的全成本列未达到节点上限。')+'以上仅用于最新一轮横向比较。下方跨轮复核另有去重和 2% 压力条件。</p></section>'
    return body
def field(data):
    h=analyse(data)
    return page(h).replace('<h2>每轮搜索',recent(h[-1])+'<h2>每轮搜索')
if __name__=='__main__':
    import sys
    path=Path(sys.argv[1])
    with path.with_name(path.stem+'_audit38.html').open('x',encoding='utf-8')as f:f.write(field(read(path)))
