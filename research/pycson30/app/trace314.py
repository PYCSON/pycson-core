"""Offline trajectory and cache-only contribution. No credential, account or order IDs."""
import core314 as c


def by_key(rows):
    offers = {}
    for k,v,p,w in rows:
        offers[k] = min(p,offers.get(k,p))
    return offers


def source_rows(raw,timing,fx):
    """Only use provenance saved at observation. Never infer it from age."""
    trace = timing.get('old_trace')
    if trace is None:
        return None
    c.check(type(trace) is dict)
    pos = trace.get('indices')
    a,b = trace.get('tried'),trace.get('kept')
    c.check(type(a) is int and type(b) is int and 0<=b<=a<=raw['searched'])
    rows = raw['offers']
    c.check(type(pos) is list and len(pos)<=b and
            all(type(i) is int and 0<=i<len(rows) and rows[i][2]=='W' for i in pos)
            and pos==sorted(set(pos)))
    keys = {c.offer(*rows[i],fx)[0] for i in pos}
    c.check(len(keys)==timing.get('rechecked_extra'))
    c.check([i for i,v in enumerate(rows) if v[2]=='W' and c.offer(*v,fx)[0] in keys]==pos)
    return dict(tried=a,kept=b,indices=pos)


def attach(r,history,fx,extra,timing=None):
    offers = [c.offer(*row[:4],fx) for row in r['offers']+r.get('manual',[])]
    now = by_key(offers)
    all_old,last = set(),{}
    for prev in history:
        last = by_key(c.offer(*v[:4],fx) for v in prev['offers']+prev.get('manual',[]))
        all_old.update(last)
    previous = set(last)
    first = now.keys()-all_old
    back = now.keys() & (all_old-previous)
    cuts = {k for k in now.keys() & previous if 100*now[k]<=95*last[k]}
    analysis = r['analysis']
    plan = analysis.get('best')
    chosen = {item[0] for item in plan['items']} if plan else set()
    summary = dict(count=len(now),new=len(first) if history else None,back=len(back),
                   cuts=len(cuts),chosen_new=len(first&chosen) if plan and history else None,
                   chosen_cuts=len(cuts&chosen) if plan and history else None,
                   matched=analysis.get('last_same_venue'),
                   same_third=(analysis.get('last_repriced') or {}).get('net',[None]*3)[2],
                   third=plan['net'][2] if plan else None)
    timing = timing or r.get('timing',{})
    trace = source_rows(r,timing,fx)
    if trace is not None:
        blocked = set(trace['indices'])
        summary.update(tried=trace['tried'],kept=trace['kept'],unique=timing['rechecked_extra'])
        if plan:
            try:
                # Only drop the W rows. A duplicate on another platform may still be used.
                baseline = plan if not blocked else next((p for p in c.search(
                    [x for j,x in enumerate(offers) if j not in blocked],r['bids'],extra)
                    if p['net'][2] is not None),None)
                summary['without'] = baseline['net'][2] if baseline else None
                summary['gain'] = plan['net'][2]-baseline['net'][2] if baseline else None
            except c.Exhausted:
                summary['limited'] = True
    r['trajectory'] = summary
    from profit314 import compare
    compare(r,offers,extra,timing)
    from bundle314 import attach as independent
    independent(r,offers,extra,last)


def card(rounds):
    if not rounds or not all('trajectory' in r for r in rounds):
        return ''
    def fmt(v):
        if v is None:
            return '—'
        if type(v) is float:
            return f'{v:+.3f}'
        return str(int(v))
    lines = ['<section><h2>跨轮复盘</h2><p>首轮作基线。首次看到指本次运行此前未见的同款磨损。重现指上一轮缺席、此前出现过。降价按相邻两轮同特征最低美元价下降至少 5% 统计，可能包含平台变化。</p>',
             '<table><tr><th>轮</th><th>去重</th><th>首次看到</th><th>重现</th><th>降价</th><th>新入选</th><th>降价入选</th><th>上轮原位保留</th><th>原十件现价</th><th>本轮最优</th></tr>']
    rows = [r['trajectory'] for r in rounds]
    for j,row in enumerate(rows,1):
        lines.append(f'<tr><td>{j}</td>'+''.join('<td>'+fmt(row.get(k))+'</td>' for k in
            ('count','new','back','cuts','chosen_new','chosen_cuts','matched','same_third','third'))+'</tr>')
    lines.append('</table><small>原位保留要求同款、同磨损和同平台。原十件现价与本轮最优均为第三笔净期望。这里比较客户端基础搜索，独立于扩展检查。空缺表示不适用、缺数据或超出工作量。</small>')
    if any('tried' in row for row in rows):
        lines.append('<h3>旧编号补查是否改善结果</h3><table><tr><th>轮</th><th>额外查验编号</th><th>通过双读编号</th><th>独有特征</th><th>撤去后第三笔</th><th>补查改善</th></tr>')
        for j,row in enumerate(rows,1):
            lines.append(f'<tr><td>{j}</td>'+''.join('<td>'+fmt(row.get(k))+'</td>' for k in
                ('tried','kept','unique','without','gain'))+'</tr>')
        lines.append('</table><small>仅移除新预搜列表之外由旧编号补回的独有 Waxpeer 特征，保留其他平台。用同一买价和参数再配十件，差值为美元每炉。搜索范围有约束，组合变化可能导致差值为负。</small>')
    else:
        lines.append('<p>此报告缺少逐件补查来源。无法按来源删除重算，未按零改善处理。</p>')
    return ''.join(lines)+'</section>'
