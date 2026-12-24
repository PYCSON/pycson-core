"""Session-local replay and private, allowlisted reports. No raw responses or HTML inputs."""
from pathlib import Path
import json
import os
import tempfile
import time
import struct
from html import escape
from collections import Counter

from core314 import (real, check, offer, asset, audit, CATALOG, DOMESTIC, Exhausted, FX, EXITS,
                     assess, UNIT, frozen_probe)
from observe314 import validate, label

VERSION = 'PYCSON314.1'


def quote_list(x):
    check(type(x) is list and len(x) <= 3)
    check(all(type(v) is int and 0 < v <= 10**9 for v in x))
    check(x == sorted(x, reverse=True))
    return x


def review(r, fx, extra, previous=None, added=(), meter=None):
    started = time.monotonic()
    check(real(fx, 1, 20) and real(extra, 0, 10000))
    validate(r['clock'])
    check(type(r['c5']) is bool)
    check(type(r['searched']) is int and 0 <= r['searched'] <= 900)
    check(len(r['seen']) == 2 and all(type(n) is int and 0<=n<=r['searched'] for n in r['seen']))
    ids = [s+str(i) for s in EXITS for i in (0,1)]
    bids, distinct, counts = {}, {}, {}
    for k in ids:
        bids[k], distinct[k] = (quote_list(r[v][k]) for v in ('bids','distinct'))
        c = r['counts'][k]
        check(len(c)==2 and all(type(n) is int and 0<=n<=10000 for n in c))
        check(len(bids[k])==min(sum(c),3) and len(distinct[k]) <= min(c[0],len(bids[k])))
        check(all(v<=bids[k][j] for j,v in enumerate(distinct[k])))
        counts[k] = list(c)
    native = []
    for s, w, venue, p in r['offers']:
        check(venue == 'W' or (venue=='Market' and 'market' in r) or (venue == 'C5' and r['c5']))
        native.append([s,w,venue,p])
    check(sum(v[2]=='W' for v in native) <= min(r['seen']))
    check(sum(v[2]=='C5' for v in native) <= 20*len(CATALOG))
    rows = [offer(*v[:4], fx) for v in native+list(added)]
    safe = {k:r[k] for k in ('clock','c5','searched','seen')}
    if 'market' in r:
        import market314
        safe['market'] = market314.validate(r['clock'],r['market'],[x for x in native if x[2]=='Market'])
    safe.update(probe=frozen_probe(bids,extra),offers=native, manual=list(added), bids=bids, distinct=distinct, counts=counts)
    split = time.monotonic()
    try:
        a = audit(rows,bids,extra,previous)
        if a['best']:
            a['known_only_same_plan'] = assess(a['best']['items'],distinct,extra)['net'][2]
        if any(v[1]!='W' for v in rows):
            a['wax_only'] = audit([v for v in rows if v[1]=='W'],bids,extra)['best']
        safe['analysis'] = a
    except Exhausted:
        safe['analysis'] = {'limit':True}
    if meter:
        meter.elapsed['normalize'] = split-started
        meter.elapsed['optimize'] = time.monotonic()-split
    return safe


def replay(path, csv_file, fx, extra,tracking=False):
    from observe314 import manual
    check(path.stat().st_size <= 30000000)
    src = json.loads(path.read_text(encoding='utf-8-sig'))
    check(src['format']==VERSION and 1<=len(src['rounds'])<=74)
    rounds = src['rounds']
    check(all(a['clock'][-1]<b['clock'][0] for a,b in zip(rounds,rounds[1:])))
    if any(r.get('manual') for r in rounds):
        raise ValueError('use original report')
    imports = manual(csv_file, rounds) if csv_file else [[] for _ in rounds]
    result = []
    for r, added in zip(rounds, imports):
        last = result[-1]['analysis'].get('best') if result else None
        item = review(r,fx,extra,last,added)
        if tracking:
            from trace314 import attach
            attach(item,result,fx,extra,r.get('timing'))
        result.append(item)
    return result


def stats(rounds):
    n = positive = passes = distinct = joint = joint_pos = 0
    occupied = set()
    for r in rounds:
        a = r['analysis']
        b = a.get('best')
        if b:
            n += 1
            positive += int(b['net'][2]>0)
            two = any(v[2] in DOMESTIC for v in r['offers']+r['manual']) and any(v[2]=='W' for v in r['offers'])
            joint += int(two)
            joint_pos += int(two and b['net'][2]>0 and any(v[1] in DOMESTIC for v in b['items']))
        if a.get('passing'):
            passes += 1
            keys = {x[0] for x in a['passing']['items']}
            if not keys & occupied:
                distinct += 1
                occupied.update(keys)
    return dict(covered=n, positive=positive, screened=passes, disjoint_greedy=distinct,
                joint=joint, joint_positive_uses_cn=joint_pos)


def fmt(x):
    return '缺数据' if x is None else f'{x:+.3f}'


def timing_card(r):
    t = r.get('timing')
    if not t:
        return ''
    v, req = t['ms'], t['requests']
    style = '合查' if t['mode']=='batch' else '逐种'
    http = sum(v[k] for k in req)
    depth_ms = r.get('depthcheck',{}).get('seconds',0)*1000
    local = v['normalize']+v['match']+v['optimize']+depth_ms
    idle = v['spacing']+v['gap']
    elapsed = v['to_result']
    parts = [f"<p><b>{style} · 到结果 {elapsed/1000:.2f} 秒</b>　预搜及准备 {v['prepared']/1000:.2f} 秒　同步核验 {(r['clock'][-1]-r['clock'][0]):.2f} 秒</p>",
             f"<p>Waxpeer {sum(req.values())} 次请求，共 {http/1000:.2f} 秒。主动等待 {idle/1000:.2f} 秒。核对及配料 {local/1000:.3f} 秒。另等 C5 {v['c5_wait']/1000:.2f} 秒。</p>",
             '<details open><summary>本轮分段计时</summary><table><tr><th>环节</th><th>请求次数</th><th>用时（秒）</th></tr>']
    for k,name in [('discover','预搜材料'),('availability','两次逐件查验'),('book','两次买单含翻页'),
                   ('own','排除本人订单'),('spacing','请求间隔'),('gap','两次读取间隔'),
                   ('match','双读匹配与买单过滤'),('normalize','核对与换算'),
                   ('optimize','去重、组合、费用与替代方案'),('c5_wait','额外等待 C5')]:
        parts.append(f"<tr><td>{name}</td><td>{req.get(k,'—')}</td><td>{v[k]/1000:.4f}</td></tr>")
    if depth_ms:
        parts.append(f'<tr><td>扩展复算与逐件剔除</td><td>—</td><td>{depth_ms/1000:.4f}</td></tr>')
    parts.append('</table><small>总时长从本轮开始到得出计算结果，不含写报告、轮间等待。请求耗时包含解析。C5 仅计重叠后额外等待。另有少量调度与整理时间。</small></details>')
    parts.append(f"<p>补查 {t['fallback_names']} 种。待查 {r['searched']} 件，首读 {r['seen'][0]} 件，第二遍核验通过 {r['seen'][1]} 件。新编号按品种统计　"+
                 '　'.join(f'{k} {n}' for k,n in t['new_seeds'].items())+'。</p>')
    if 'rechecked_extra' in t:
        used = t['extra_used']
        suffix = f"最佳方案用了 {used} 件。" if used is not None else "本轮没有可比较的最佳方案。"
        parts.append(f"<p>本轮预搜列表之外，凭旧编号在 Waxpeer 两次核实的额外材料 {t['rechecked_extra']} 件。{suffix}没有沿用旧价。</p>")
    if t.get('rejected'):
        parts.append('<p>首读未能核对的在售行　'+
                     '　'.join(f'{k} {v}' for k,v in t['rejected'].items())+'。复核缺项请用逐种对照。</p>')
    return ''.join(parts)


def page(rounds, fx, extra):
    st = stats(rounds)
    parts = ['''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline'">
<title>PYCSON 3.14 · 同轮观测</title><style>
body{font:16px/1.65 system-ui,sans-serif;background:#f2f5f6;color:#183043;max-width:1050px;margin:auto;padding:18px}
section{background:white;padding:18px;margin:20px 0;border-top:3px solid #167568;overflow:auto}
h2{margin:0}td,th{white-space:nowrap;padding:6px 10px;border-bottom:1px solid #dde6e9;text-align:right}
td:first-child,th:first-child{text-align:left}table{border-collapse:collapse;width:100%}b{color:#006359}
details{margin:13px 0}summary{cursor:pointer}small{color:#52656a}</style>
<h1>PYCSON 3.14　同轮观测</h1>''',
             f"<b>{len(rounds)} 轮　有第三笔估值 {st['covered']}　正值 {st['positive']}　通过模型 {st['screened']}　顺序剔除重复材料后 {st['disjoint_greedy']}</b>",
             f"<p>同轮有国内外材料且能估值 {st['joint']} 轮，其中最佳方案使用国内材料且第三笔为正 {st['joint_positive_uses_cn']} 轮。未扣跨轮买单复用，不能按此推算日频。</p>",
             f'<p>单位美元，北京时间。人民币换算 {fx:.6f}，每炉另加 {extra:.3f}。普通保密，F 吞天巨蛇战痕，M 为 Snakebite 系列（MP9 久经或破损、G 破损 Galil、T 久经 XOXO），Z 奥林匹斯久经，A 为 Clutch 系列（AUG、S 久经 Cortex、R 久经 Mortis），K 为 Fever（UMP、D 代表 AK Searing Rage、B 代表 Glock Shinobu），H 为 Entombed。只评估全久经出口。最多六件同系列。</p>',
             '<small>按订单编号配对后按价格从高到低排序，匿名也计入，另列具名不同买家压力。通过模型要求第三笔为正、第二笔至少 1、最大单产物回款占比 ≤45% 及最低回款门槛。两次可见不保证交货或成交。余额、手续费和持有期均为情景假设。仅供研究。</small>']
    if rounds and 'depthcheck' in rounds[-1]:
        parts[0] = parts[0].replace('3.14','3.14.3' if 'reverse_price' in rounds[-1] else '3.14.2')
        parts[1] = parts[1].replace('<b>','<b>原版统计　')
        passes=sum(bool(r['depthcheck']['trial']['passing']) for r in rounds)
        available=sum(bool(r['depthcheck']['patterns']) for r in rounds)
        parts.insert(2,f"<p><b>扩展检查　可估值 {available} 轮，发现过线配比 {passes} 轮。</b>两套统计有重叠，不能相加。跨轮可能复用材料和买单。</p>")
    elif rounds and 'timing' in rounds[-1]:
        parts[0] = parts[0].replace('3.14','3.14.1')
    if rounds and 'trajectory' in rounds[-1]:
        from trace314 import card as trace_card
        import re
        parts[0] = re.sub(r'3[.]14(?:[.]\d+)?','3.14.7',parts[0])
        from profit314 import card as profit_card
        if all('independent' in r for r in rounds):
            from bundle314 import overview
            parts.append(overview(rounds))
        parts.append(profit_card(rounds))
        parts.append(trace_card(rounds))
    for j, r in reversed(list(enumerate(rounds,1))):
        a = r['analysis']
        sources = Counter(t[2] for t in r['offers']+r['manual'])
        parts.append(f"<section><h2>第 {j} 轮　{label(r['clock'][0])} – {label(r['clock'][-1])[11:]}</h2>")
        parts.append('<p>平台双读挂牌　'+('　'.join(f'{k} {n}' for k,n in sources.items()) or '未见合格材料')
                     +('　含手动复核' if r['manual'] else '')+'</p>')
        if 'market' in r:
            info = r['market']
            lag = max(abs(t[0]-t[2]) for t in info['passes'])
            parts.append(f"<p>Market 同步双读　首读 {info['seen'][0]}，复读 {info['seen'][1]}，"
                         f"同挂单保留 {info['kept']}。两站最大请求起始差 {lag:.2f} 秒。美元单位待对照实价。</p>")
        if 'independent' in r:
            from bundle314 import card as bundle_card
            parts.append(bundle_card(r))
        if 'reverse_price' in r:
            from price314 import card as price_card
            parts.append(price_card(r))
        parts.append(timing_card(r))
        if 'depthcheck' in r:
            from depthcheck314 import card
            parts.append(card(r))
        if r.get('timing') and not any(v[2]=='W' for v in r['offers']):
            parts.append('<p><strong>没有 Waxpeer 材料通过双读。请先检查预搜与首读情况，不能据此判断市场无机会。</strong></p>')
        if r['c5']:
            parts.append('<p>C5 模式需另核商品 ID、普通版、价格单位与实际交付。</p>')
        prices = ' / '.join(fmt(v) for v in r['probe']['net'])
        parts.append(f'<p>六系列旧成本对照（不计机会）　第一至三笔 {prices}。只更新出口，未确认旧材料仍在。</p>')
        if a.get('limit'):
            parts.append('<p>超过搜索预算，未给出结论。</p></section>')
            continue
        parts.append(f"<p>去重 {a['unique']} 件，可配 {a['feasible']} 种比例，第三笔覆盖 {a['covered']} 种。缺第三笔的产物　{', '.join(a['missing']) or '无'}。</p>")
        if a['last_seen'] is not None:
            parts.append(f"<p>上轮最佳十件中仍可见 {a['last_seen']} 件，原平台仍可见 {a['last_same_venue']} 件。</p>")
        parts.append('<table><tr><th>方案</th><th>件数</th><th>完整成本</th><th>第一笔</th><th>第二笔</th><th>第三笔</th><th>集中度</th><th>亏损概率</th></tr>')
        for key, title in [('best','第三笔最高'), ('six','六系列补料'), ('no_falak','不含 F'), ('passing','通过模型'), ('reserve','剔除最佳十件'), ('last_repriced','原十件重估'), ('wax_only','只用 Waxpeer')]:
            if key not in a:
                continue
            b = a[key]
            if not b or b=='LIMIT':
                parts.append('<tr><td>'+title+'</td><td colspan="7">'+('超出预算' if b=='LIMIT' else '无符合条件的估值')+'</td></tr>')
                continue
            vals = [title,b['mix'],f"{b['cost']:.3f}",*map(fmt,b['net']),
                    '—' if b['peak'] is None else f"{b['peak']:.1%}",
                    '—' if b['loss'] is None else f"{b['loss']:.1%}"]
            parts.append('<tr>'+''.join('<td>'+escape(x)+'</td>' for x in vals)+'</tr>')
        parts.append('</table>')
        if a['best']:
            b = a['best']
            parts.append(f"<p>最佳方案仅计不同具名买家的第三笔　{fmt(a['known_only_same_plan'])}。第三笔最差单次损益　{fmt(b['worst'])}。</p>")
            parts.append('<details><summary>查看十件材料</summary><table><tr><th>种类</th><th>平台</th><th>原始磨损</th><th>美元标价</th></tr>')
            for k,v,p,_ in b['items']:
                w = struct.unpack('>f',bytes.fromhex(k[1:]))[0]
                parts.append(f'<tr><td>{k[0]}</td><td>{v}</td><td>{w:.10f}</td><td>{p/UNIT:.4f}</td></tr>')
            parts.append('</table></details>')
        parts.append('<details><summary>查看十二个产物的买单</summary><table><tr><th>久经产物</th><th>前 3 笔</th><th>匿名笔数</th></tr>')
        for s, pair in EXITS.items():
            for i,name in enumerate(pair):
                k = s+str(i)
                prices = ' / '.join(f'{x/1000:.3f}' for x in r['bids'][k]) or '无'
                parts.append(f"<tr><td>{k}　{name}</td><td>{prices}</td><td>{r['counts'][k][1]}</td></tr>")
        parts.append('</table></details></section>')
    return ''.join(parts)+'</html>'


def write(folder, run, rounds, fx, extra, offline=False):
    folder.mkdir(exist_ok=True)
    dst = folder/(('replay314_' if offline else 'check314_')+run)
    obj = dict(format=VERSION, fx=fx, extra=extra, rounds=rounds, summary=stats(rounds))
    if rounds and all('independent' in r for r in rounds):
        from bundle314 import summary
        obj['independent_summary'] = summary(rounds)
    for ext, text in [('.json',json.dumps(obj, ensure_ascii=False, allow_nan=False)),('.html',page(rounds,fx,extra))]:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf8', dir=folder, delete=False) as tmp:
            tmp.write(text)
        os.replace(tmp.name, dst.with_suffix(ext))
    return dst.with_suffix('.json')
