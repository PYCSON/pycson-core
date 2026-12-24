"""Offline attribution under the same bids. No rows sent, stored or bought here."""
from collections import Counter
import core314 as c


def split(plan):
    """Use the same fixed ten for both legs of the waterfall."""
    ask=sum(r[2] for r in plan['items'])/c.UNIT
    proceeds=plan['net'][2]+plan['cost']
    gross=proceeds/c.SELL-ask
    return dict(mix=plan['mix'],ask=ask,gross=gross,buy_drag=plan['cost']-ask,
                sell_drag=proceeds/c.SELL-proceeds,net3=plan['net'][2],net2=plan['net'][1],
                margin=min(plan['net'][1]-1,plan['net'][2]),passed=plan['pass_model'],
                supplement=sum(k[0] in c.EXPANSION for k,*_ in plan['items']),
                sources=dict(Counter(v for _,v,*_ in plan['items'])))


def pick(plans):
    return max((p for p in plans if p['net'][2] is not None and p['peak']<=.45 and p['floor_ok']),
               key=lambda p:min(p['net'][1]-1,p['net'][2]),default=None)


def compare(r,offers,extra,timing):
    # Only trust a small local enum from imported timing information.
    group=timing.get('discovery_group')
    out=dict(group=group if group in ('base','supplement','fever') else 'unknown',
             added=len({k for k,*_ in offers if k[0] in c.EXPANSION}))
    r['sourcing']=out
    restricted=[x for x in offers if x[0][0] not in c.EXPANSION]
    wax=[x for x in offers if x[1]=='W']
    for label,rows in [('all',offers),('base',restricted),('wax',wax)]:
        if label!='all' and rows==offers:
            out[label]=out['all']
            continue
        try:
            plan=pick(c.search(rows,r['bids'],extra))
            out[label]=split(plan) if plan else None
        except c.Exhausted:
            out[label]=None
            out[label+'_limit']=True
    if out['all']:
        for label in ('base','wax'):
            if out[label]:
                out[label+'_gain']=out['all']['margin']-out[label]['margin']


def card(rounds):
    if not all('sourcing' in r for r in rounds):
        return ''
    def usd(x):
        return '—' if x is None else f'{x:+.3f}'
    groups={'base':'原组','supplement':'补料','fever':'Fever','unknown':'未记录'}
    text=['<section><h2>换材料或平台能省多少</h2>',
          '<p>同一轮的买单保持不变。每次分别用全部材料、去掉 G/T/R 与新增的 AK、Glock、仅用 Waxpeer 重新配料。每炉取第二笔净额减 1 与第三笔净额中较小的值，记作余量。改善按余量计算，两个比较可能重叠。</p>',
          '<table><tr><th>轮</th><th>预搜</th><th>补料可见 / 入选</th><th>配比</th><th>采购来源</th><th>余量</th><th>补料改善</th><th>多平台改善</th></tr>']
    for j,r in enumerate(rounds,1):
        a=r['sourcing']
        plan=a['all'] or {}
        sources=' '.join(f'{v}×{n}' for v,n in sorted(plan.get('sources',{}).items()))
        cells=[j,groups[a['group']],str(a['added'])+' / '+str(plan.get('supplement','—')),
               plan.get('mix','—'),sources or '—',usd(plan.get('margin')),
               usd(a.get('base_gain')),usd(a.get('wax_gain'))]
        text.append('<tr>'+''.join(f'<td>{v}</td>' for v in cells)+'</tr>')
    text.extend(['</table><small>只比较客户端基础搜索范围内通过占比与最低回款检查、第三笔完整的组合。去掉补料仍保留已核验的其他品种。此处不等于原组重新采集。— 表示无法比较。新旧组会复查前轮编号。</small>',
                 '<h3>同一炉从毛利到净额</h3><table><tr><th>轮</th><th>挂牌总价</th><th>第三笔毛利</th><th>采购及固定成本增量</th><th>回款扣减</th><th>第二笔净额</th><th>第三笔净额</th><th>通过模型</th></tr>'])
    for j,r in enumerate(rounds,1):
        a=r['sourcing']
        p=a['all']
        if not p:
            reason='搜索超出预算' if a.get('all_limit') else '没有符合条件的完整估值'
            text.append(f'<tr><td>{j}</td><td colspan="7">{reason}</td></tr>')
            continue
        cells=[j,f"{p['ask']:.3f}",usd(p['gross']),usd(-p['buy_drag']),usd(-p['sell_drag']),
               usd(p['net2']),usd(p['net3']),'是' if p['passed'] else '否']
        text.append('<tr>'+''.join(f'<td>{v}</td>' for v in cells)+'</tr>')
    text.append('</table><small>毛利与两项扣减均按所选净额方案计算。未收到实际回款。订单按编号配对、按价格排序，匿名买单无法确认不同买家身份。</small></section>')
    return ''.join(text)
