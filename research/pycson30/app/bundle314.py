"""Independent all-FT search. Multiple pins can span venues and collections."""
from collections import Counter, defaultdict
from math import isfinite, ceil
from itertools import combinations
import struct

import ceiling314 as ce
import core314 as c
import observe314 as obs
import price314


def parse(query, fx):
    pins = []
    for spec in query.replace('；',';').split(';'):
        item,price = spec.replace('，',',').rsplit(',',1)
        code,w,v = price314.parse(item)
        c.check(code!='F')
        pins.append(c.offer(obs.skin(code,w),w,v,float(price),fx))
    c.check(1<=len(pins)<=3 and len({r[0] for r in pins})==len(pins))
    return tuple(pins)


def margin(plan):
    return min(plan['net'][1]-1,plan['net'][2])


def solve(rows,bids,extra,pins=(),budget=c.LIMIT):
    """Rank by the worse surplus. An optimistic bound never passes a plan."""
    pins = tuple(pins)
    used = {x[0] for x in pins}
    c.check(len(used)==len(pins)<=3 and all(k[0]!='F' for k in used))
    c.check(c.real(extra,0,10000))
    supplies = c.pool(x for x in rows if x[0][0]!='F' and x[0] not in used)
    pinned = Counter(c.series(k) for k in used)
    groups = [s for s in 'MZAKH' if all(len(bids.get(s+j,()))==3 for j in '01')]
    result = dict(covered=groups,best=None,complete=True,attempts=0,below_min=0,
                  pins=pins,replaced=len(used & {x[0] for x in rows}))
    if not pinned.keys()<=set(groups):
        return dict(result,complete=False,missing_pin_book=True)
    quotes = [(c.series(k),k,v,p/c.UNIT,w/1e9) for g in supplies.values()
              for k,v,p,w in g.values() if c.series(k) in groups]
    tables = ce.lower_tables(quotes,ce.BASE)
    weight = sum(x[3] for x in pins)
    price = sum(x[2] for x in pins)
    fixed = .99+extra+c.SITE*max(1,len({x[1] for x in pins}))+price/c.UNIT*c.BUY
    todo = []
    for mix in ce.patterns(groups):
        if not pinned<=Counter(dict(mix)):
            continue
        need = tuple((s,n-pinned[s]) for s,n in mix if n>pinned[s])
        if any(len(tables[0][1].get(s,()))<=n for s,n in need):
            continue
        lower = fixed+max(sum(tab[s][n] for s,n in need)-t*(3.795-weight/1e9)
                          for t,tab in tables)
        payouts = [(bids[s+j],n*c.SELL/20000) for s,n in mix for j in '01']
        if any(b[2]*.9506*.98/1000<12 for b,_ in payouts):
            continue
        second,third = [sum(b[j]*factor for b,factor in payouts) for j in (1,2)]
        if max(b[2]*factor for b,factor in payouts)>.45*third+1e-9:
            continue
        todo.append((min(second-1,third)-lower+ce.EPS,need))
    work = [budget]
    front = {}
    best = uncertain = float('-inf')
    try:
        for upper,need in sorted(todo,reverse=True):
            if upper<best:
                break
            result['attempts']+=1
            lists = [[(weight,price,pins)]] if pins else []
            for s,n in need:
                if s not in front:
                    front[s] = c.frontier([g for k,g in supplies.items() if c.series(k)==s],work)
                lists.append(front[s][n])
            pick = c.join(lists,extra,work)
            if not pick:
                continue
            active = {c.series(x[0]) for x in pick}
            minimum = .2316 if 'A' in active else .215 if 'H' in active else .1905
            if sum(x[3] for x in pick)/1e10<minimum:
                # Low-wear dominance is one-sided. A pricier witness may clear the floor.
                result['below_min']+=1
                uncertain = max(upper,uncertain)
                continue
            plan = c.assess(pick,bids,extra)
            if plan['peak']<=.45 and plan['floor_ok'] and margin(plan)>best:
                best = margin(plan)
                c.check(best<=upper+1e-6)
                result['best'] = plan
    except c.Exhausted:
        result['complete'] = False
    if isfinite(uncertain) and uncertain>=best:
        result['complete'] = False
    return result


def limits(rows,bids,extra):
    """Favourable necessary conditions only, in USD. Treat k pins as new,
    with ideal wear. Only the remaining paid inputs need to activate venues.
    Dropping residuals and new venue fees means the ceiling can only rise.
    """
    active = [s for s in 'MZAKH' if all(len(bids.get(s+j,()))==3 for j in '01')]
    quotes = [(c.series(k),k,v,p/c.UNIT,w/1e9) for k,v,p,w in rows if c.series(k) in active]
    estimate = ce.lower(quotes,ce.BASE,extra)
    levels = {s:[sum(bids[s+j][i] for j in '01')*c.SELL/20000 for i in (1,2)]
              for s in active}
    cache = {}
    output = {}
    for pat in ce.patterns(active):
        received = [sum(n*levels[s][j] for s,n in pat) for j in (0,1)]
        labels = ''.join(s*n for s,n in pat)
        for k in range(1,4):
            for free in set(combinations(labels,k)):
                paid = tuple((s,n-free.count(s)) for s,n in pat if n>free.count(s))
                if paid not in cache:
                    cache[paid] = estimate(paid)
                cost = cache[paid]
                if not isfinite(cost):
                    continue
                third = received[1]-cost+ce.EPS
                cap = min(received[0]-1-cost+ce.EPS,third)/c.BUY
                rec = output.setdefault(str(k),dict(free_third=third,max_total=cap))
                rec['free_third'] = max(rec['free_third'],third)
                rec['max_total'] = max(rec['max_total'],cap)
    return output


def grade(key):
    w = struct.unpack('>f',bytes.fromhex(key[1:]))[0]
    return {'M':'P','D':'E','B':'L'}.get(key[0],key[0]) if w>=.38 else key[0]


def signals(groups,previous):
    """At most the cheapest three signatures per grade. Reference the median
    of ranks 4-8. Prior or other-site prices are triggers, never inventory.
    """
    by_grade = defaultdict(list)
    for key,g in groups.items():
        by_grade[grade(key)].append(min(g.values(),key=lambda x:(x[2],x[1])))
    hits = []
    for series_rows in by_grade.values():
        line = sorted(series_rows,key=lambda x:(x[2],x[3],x[0]))
        sixth = line[5][2] if len(line)>=8 else None
        for x in line[:3]:
            key,v,p,w = x
            references = dict(cross=max(q[2] for q in groups[key].values()),
                              prior=previous.get(key),peer=sixth)
            reasons = {k:price for k,price in references.items() if price and p*100<=price*95}
            if reasons:
                hits.append((x,reasons))
    # Prefer cheap anomalies over large spreads on expensive inventory.
    return sorted(hits,key=lambda h:(h[0][2],h[0][3],h[0][0]))


def attach(r,rows,extra,previous=None):
    independent = [x for x in rows if x[0][0]!='F']
    groups = c.pool(independent)
    # Only paired same-skin float32 comparisons count as cross-listed discounts.
    low = {k:min(g.values(),key=lambda x:(x[2],x[1])) for k,g in groups.items()
           if len(g)>1 and min(x[2] for x in g.values())*100<=95*max(x[2] for x in g.values())}
    data = solve(independent,r['bids'],extra)
    data['limits'] = limits(independent,r['bids'],extra)
    data.update(unique=len(groups),spreads=len(low),paired=sum(len(g)>1 for g in groups.values()))
    plan = data['best']
    if plan:
        data['known_third'] = c.assess(plan['items'],r['distinct'],extra)['net'][2]
        hits = [x for x in plan['items'] if low.get(x[0])==x]
        data['hits'] = len(hits)
        if hits:
            # Lose only these cheap postings. Other sites for the same asset remain legal.
            back = solve([x for x in independent if x not in hits],r['bids'],extra)
            data['fallback'] = back
    triggers = signals(groups,previous or {})
    data['triggers'] = len(triggers)
    data['locks'] = []
    for j,(_,why) in enumerate(triggers[:3],1):
        # This is a cheap diagnostic path. The unrestricted solve above can
        # choose any subset, even if it was not flagged by the screen.
        trial = solve(independent,r['bids'],extra,[x for x,_ in triggers[:j]],budget=1_500_000)
        trial['reason'] = why
        data['locks'].append(trial)
    r['independent'] = data


def experiment(r,query,fx,extra):
    rows = [c.offer(*x[:4],fx) for x in r['offers']+r.get('manual',[])]
    r['hypothetical'] = solve(rows,r['bids'],extra,parse(query,fx))


def card(r):
    d = r['independent']
    out = [f"<h3>排除整个 Arabesque 系列 · 五系列重配</h3>"
           f"<p>去重 {d['unique']} 件。跨站同款同磨损 {d['paired']} 件，价差至少 5% 的有 {d['spreads']} 件。"
           f"具备第三笔的系列　{'、'.join(d['covered']) or '无'}。仅评估有完整报价的久经产物。</p>"]
    def describe(title,data,trial=False):
        plan = data['best']
        out.append('<b>'+title+'</b>')
        if not data['complete']:
            out.append('　覆盖不全，存在缺单、磨损下界未决或计算预算不足。')
        if not plan:
            out.append('<p>没有找到合格的十件配比。</p>')
            return
        passed = '模型过线' if plan['pass_model'] else '未过线'
        out.append(f"<p>{plan['mix']}　成本 {plan['cost']:.4f}　第二笔 {plan['net'][1]:+.4f}　"
                   f"第三笔 {plan['net'][2]:+.4f}　余量 {margin(plan):+.4f}　{passed}。"
                   f"单炉亏损概率 {plan['loss']:.1%}，最差 {plan['worst']:+.4f} 美元。</p>")
        out.append('<details><summary>十件明细 · 价格换算为美元</summary><table>'
                   '<tr><th>类别</th><th>材料</th><th>磨损</th><th>站点</th><th>美元</th></tr>')
        for row in plan['items']:
            key,v,p,_ = row
            w = struct.unpack('>f',bytes.fromhex(key[1:]))[0]
            tag = grade(key)
            flag = ('试算锁定' if trial else '观测锁定') if row in data['pins'] else '观测'
            out.append(f'<tr><td>{flag}</td><td>{c.CATALOG[tag]}</td><td>{w:.9f}</td><td>{v}</td><td>{p/c.UNIT:.6f}</td></tr>')
        out.append('</table></details>')
    if d['limits']:
        out.append('<table><tr><th>新增件数</th><th>免费且理想磨损时第三笔净额上限</th><th>双门槛下总挂牌上限（美元）</th></tr>')
        for k,rec in sorted(d['limits'].items()):
            cap = rec['max_total']
            value = '即使免费也不足' if cap<0 else f"≤ {ceil(cap*10000)/10000:.4f}"
            out.append(f"<tr><td>{k}</td><td>{ceil(rec['free_third']*10000)/10000:+.4f}</td><td>{value}</td></tr>")
        out.append('</table><small>仅可排除，不代表低于上限就能通过。假设新增材料不另付开站费，'
                   '放松磨损、低余额、占比与回款下限。缺失买单的系列不参与。两列分别优化。</small>')
    describe('本轮重新选料',d)
    if d['best']:
        known = d['known_third']
        out.append(f"<p>入选的跨站低价共 {d['hits']} 件。只保留可确认不同买家的第三笔　"+
                   ('深度不足' if known is None else f'{known:+.4f}')+'。</p>')
    if 'fallback' in d:
        describe('移除本炉跨站低价挂牌后重新补齐',d['fallback'])
    out.append(f"<p>出现 {d['triggers']} 个低价信号。每档只看最便宜三件，与第六件（至少八件时）、另站同件或上轮同件相比便宜至少 5%。按美元价取前三件依次锁定。以下为重叠试算，不能累加。</p>")
    labels = dict(cross='跨站',prior='上轮',peer='同档')
    for j,case in enumerate(d['locks'],1):
        k,v,p,_ = case['pins'][-1]
        reasons = '、'.join(labels[a] for a in case['reason'])
        describe(f'锁定 {j} 件 · 本次加入 {grade(k)} / {v} / {p/c.UNIT:.3f} 美元（{reasons}）',case)
    if 'hypothetical' in r:
        h = r['hypothetical']
        describe(f"锁定 {len(h['pins'])} 件的假设试算，替换 {h['replaced']} 个已见特征，不计入机会",h,True)
    out.append('<p>按第二笔净额减 1 与第三笔净额中的较小值排序。第三笔须大于零。报价未锁定，模型金额不等于成交利润。</p>')
    return ''.join(out)


def summary(rounds):
    """Count paired witnesses once per round. Never score the offline pin experiment."""
    data = [r['independent'] for r in rounds if 'independent' in r]
    eligible = [d for d in data if d['best']]
    passing = [d for d in eligible if d['best']['pass_model']]
    return dict(rounds=len(data),valued=len(eligible),passing=len(passing),
                all_five=sum(len(d['covered'])==5 for d in data),
                incomplete=sum(not d['complete'] for d in data),
                positive_known_third=sum((d['known_third'] or 0)>0 for d in passing),
                market_read=sum('market' in r for r in rounds),
                market_paired=sum(bool(r.get('market',{}).get('kept')) and
                                  any(x[2]=='W' for x in r['offers']) for r in rounds))


def overview(rounds):
    s = summary(rounds)
    text = [f"<section><h2>五系列重配 · 排除 Falak</h2><p>有估值 {s['valued']} / {s['rounds']} 轮，"
            f"模型过线 {s['passing']} 轮，其中换成不同已知买家第三笔仍正 {s['positive_known_third']} 轮。"
            f"五系列买单齐全 {s['all_five']} 轮，搜索未决 {s['incomplete']} 轮。</p>",
            f"<p>自动读取 Market {s['market_read']} 轮，双站均有材料 {s['market_paired']} 轮。"
            "手动加料仅在明细标注。统计只看当轮自由配料结果，锁定试算另列。重复轮次可能是同一机会。</p>",
            "<table><tr><th>轮</th><th>低价信号</th><th>自由配比</th><th>第二笔</th><th>第三笔</th>"
            "<th>锁一件</th><th>锁两件</th><th>锁三件</th></tr>"]
    for i,r in enumerate(rounds,1):
        d = r['independent']
        p = d['best']
        nets = ['—','—'] if not p else [f'{x:+.3f}' for x in p['net'][1:]]
        locks = [f"{a['best']['net'][2]:+.3f}" if a['best'] else '—' for a in d['locks']]
        parts = [i,d['triggers'],p['mix'] if p else '—']+nets+locks+['—']*(3-len(locks))
        text.append('<tr>'+''.join(f'<td>{v}</td>' for v in parts)+'</tr>')
    text.append('</table><small>末三列为按低价信号依次锁定后重配的第三笔净额（美元）。横线表示缺信号或缺有效解。若有预算或磨损限制，以逐轮说明为准。</small></section>')
    return ''.join(text)
