"""All-FT diagnostics. A bound can reject a mix, never approve a purchase."""
import time
import struct
import core314 as c
import ceiling314 as ce

# Conservative wear lower bounds for the all-FT screen. Preserve existing four-series
# guard rails and ensure the Legion of Anubis and MP7 clear the FT boundary.
LOW={'F':.1505,'M':.1905,'Z':.1905,'A':.2316,'K':.1505,'H':.215}
MAX_TRIES=60


def series(key):
    return 'A' if key[0]=='S' else key[0]


def calculate(rows,bids,extra):
    quotes=[(series(k),k,v,p/c.UNIT,w/1e9) for k,v,p,w in rows]
    book={s:[x/1000 for x in line] for s,line in bids.items()}
    return ce.bounds(quotes,book,extra)


def scan(rows,bids,extra,tab):
    # Screen all patterns with depth. Only spend search on survivors.
    unique=c.pool(rows)
    tables={}
    work=[c.LIMIT]
    records=[r for r in tab['records'] if r['third_max']>=0]
    records.sort(key=lambda r:(r['margin'] is not None and r['margin']>=0,r['third_max']),reverse=True)
    found=[]
    attempted=uncertain=0
    try:
        for r in records[:MAX_TRIES]:
            pat={u[0]:int(u[1:]) for u in r['mix'].split()}
            minimum=max(LOW[s] for s in pat)
            lists=[]
            for s,n in pat.items():
                if s not in tables:
                    groups=[v for k,v in unique.items() if series(k)==s]
                    tables[s]=c.frontier(groups,work)
                lists.append(tables[s][n])
            pick=c.join(lists,extra,work)
            attempted+=1
            if not pick:
                continue
            mean=sum(v[3] for v in pick)/1e10
            if mean<minimum:
                # More expensive, higher-wear choices might be valid.
                uncertain+=1
                continue
            # assess preserves a stricter .1905 floor when Clutch is absent.
            if mean<.1905:
                uncertain+=1
                continue
            plan=c.assess(pick,bids,extra)
            if plan['net'][2] is not None and plan['net'][2]>0:
                found.append(plan)
    except c.Exhausted:
        pass
    found.sort(key=lambda x:x['net'][2],reverse=True)
    return dict(survivors=len(records),attempted=attempted,uncertain=uncertain,
                untested=len(records)-attempted,positive=len(found),
                best=next(iter(found),None),passing=next((p for p in found if p['pass_model']),None))


def inspect(r,fx,extra):
    start=time.monotonic()
    rows=[c.offer(*row[:4],fx) for row in r['offers']+r.get('manual',[])]
    b=r['bids']
    report=calculate(rows,b,extra)
    scan_result=scan(rows,b,extra,report)
    for label in ('best','passing'):
        candidate=scan_result[label]
        if candidate:
            candidate['named_third']=c.assess(candidate['items'],r.get('distinct',{}),extra)['net'][2]
    frozen=scan_result['best'] or r.get('analysis',{}).get('best')
    removal=[]
    if frozen:
        # Native diagnostic. For each physical signature remove ALL platforms,
        # then re-evaluate all mixes that can still be positive. If the ceiling
        # alone excludes the original universe, this follows by set inclusion.
        base=ce.best(report,'third_max')
        if base and base['third_max']>=0:
            for pos,(k,v,p,w) in enumerate(frozen['items'],1):
                if time.monotonic()-start>6:
                    break
                reduced=[x for x in rows if x[0]!=k]
                tab=calculate(reduced,b,extra)
                bound=ce.best(tab,'third_max')
                mark='unknown'
                replacement=None
                if not bound or bound['third_max']<0:
                    mark='blocked'
                else:
                    alt=scan(reduced,b,extra,tab)
                    if alt['best']:
                        mark='alternative'
                        replacement=alt['best']['net'][2]
                    elif not alt['untested'] and not alt['uncertain']:
                        mark='blocked'
                removal.append(dict(position=pos,code=k[0],result=mark,net=replacement))
    return dict(covered=report['covered'],missing=report['missing'],patterns=len(report['records']),
                margin_best=ce.best(report),non_f=ce.best(report,exclude='F'),
                third_best=ce.best(report,'third_max'),trial=scan_result,removals=removal,
                checked_plan=frozen['mix'] if frozen else None,
                seconds=round(time.monotonic()-start,4))


def attach(r,fx,extra):
    r['depthcheck']=inspect(r,fx,extra)
    return r


def card(r):
    z=r.get('depthcheck')
    if not z:
        return ''
    t=z['trial']
    lines=['<h3>3.14.2　全久经配比扩展检查</h3>',
           f"<p>具备第三笔与材料的系列　{' / '.join(z['covered']) or '无'}。检查 {z['patterns']} 种配比，耗时 {z['seconds']:.2f} 秒。只评价本次看见的库存和有报价的出口。</p>"]
    if z['missing']:
        lines.append('<p>有材料但缺少完整第三笔，跳过这些系列　'+' / '.join(z['missing'])+'。</p>')
    for label,k,m in [('第三笔净期望上限（放宽集中度）','third_best','third_max'),
                      ('满足全部门槛的余量上限','margin_best','margin'),
                      ('排除整个 Arabesque 系列后的余量上限','non_f','margin')]:
        a=z[k]
        msg=f"{a[m]:+.4f} 美元　{a['mix']}" if a else '无满足必要条件的配比'
        lines.append(f'<p>{label}　<b>{msg}</b></p>')
    gate=z['margin_best']
    if gate and gate['margin']<0:
        delta=-gate['margin']/ce.BUY
        lines.append(f'<p>若只调整在售价格，且库存、出口和成本参数不变，十件标价合计至少还需下降约 {delta:.3f} 美元才可能通过。此为必要条件。</p>')
    lines.append('<small>余量同时考虑第二笔至少赚 1 美元、第三笔为正、单产物贡献不高于 45% 和最低回款。上限小于零可排除本范围，非负仍待逐件验证。上限不是实得利润。</small>')
    lines.append(f"<p>第三笔上限非负 {t['survivors']} 种，尝试 {t['attempted']} 种，低磨损边界未定 {t['uncertain']} 种，未完成 {t['untested']} 种，已找到第三笔正值 {t['positive']} 种。另行统计，不加入原版累计次数。</p>")
    for k,label in [('best','查到的最高正值'),('passing','满足模型条件')]:
        v=t[k]
        if v:
            lines.append(f"<p>{label}　{v['mix']}，第三笔 {v['net'][2]:+.4f} 美元，单款贡献 {v['peak']:.2%}。</p>")
            named=v['named_third']
            pressure='不足三笔' if named is None else f'{named:+.4f} 美元'
            lines.append(f"<details><summary>{label} · 查看十件及回款</summary><p>成本 {v['cost']:.4f} 美元，第二笔净期望 {v['net'][1]:+.4f} 美元，第三笔只计具名不同买家时为 {pressure}。</p>")
            lines.append('<table><tr><th>序号</th><th>材料</th><th>平台</th><th>磨损</th><th>美元标价</th></tr>')
            for j,(key,venue,price,_) in enumerate(v['items'],1):
                wear=struct.unpack('>f',bytes.fromhex(key[1:]))[0]
                lines.append(f'<tr><td>{j}</td><td>{key[0]}</td><td>{venue}</td><td>{wear:.10f}</td><td>{price/c.UNIT:.4f}</td></tr>')
            lines.append('</table></details>')
    if z['removals']:
        stats={'unknown':'未定','blocked':'未能保持第三笔正值','alternative':'仍有第三笔正值'}
        lines.append(f"<p>逐件移除再重配　{z['checked_plan']}，检查了 {len(z['removals'])}/10 件。只检验第三笔，不代表通过全部门槛。</p>")
        for v in z['removals']:
            val=f" {v['net']:+.4f}" if v['net'] is not None else ''
            lines.append(f"<div>第 {v['position']} 件（{v['code']}）　{stats[v['result']]}{val}</div>")
    return ''.join(lines)
