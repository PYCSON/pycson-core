"""B only. Separate quotes requested before the last input from later reads."""
from dataclasses import replace
import accountcheck, cue, identity, paired, ten


def page_book(r, x, links, bad):
    import source8
    a,b,books=next((a,b,books) for a,b,books in
                  paired.freeze(r,exclude=bad,accept=source8.complete) if a<=x<b)
    return (str(a),str(b)),links.reduce(books)


def assess(db,s):
    import source8,repeat8
    pin=s.pin
    first,second=s.left,s.right
    cut,stop=first['stop'],second['stop']
    if not paired.timecheck(first,second)['compatible']:
        return dict(status='clock_conflict')
    if (not second.get('supply_mode') or second['audit'].get('supply_pages')!=[True]*4
            or second['audit']['order_clock']['status']!='bounded'):
        return dict(status='fields_unknown')
    # Rebuild at the original decision, never at the second read. Gating
    # rejects relabelled physical items and charges retained price cuts a slot.
    lots,_=ten.material(db,pin,cut,supplements=True)
    by_key={q.key:q for q in lots}
    fixed=[]
    for q in s.locked:
        r=by_key.get(q.key)
        if not r or r!=replace(q,gated=True,cut_mills=r.cut_mills):
            return dict(status='changed_at_lock')
        fixed.append(r)
    base={r.key for r in fixed if r.base}
    if len(fixed)!=10 or len({r.bucket for r in fixed})!=10 or len(base) not in (8,9):
        return dict(status='role_mismatch')
    original,_=ten.material(db,pin,pin.end,supplements=True)
    anchors=[q for q in original if q.key in base and q.base]
    if len(anchors)!=len(base):return dict(status='anchor_missing')
    check=source8.inspect(db,s,repeat=dict(base=anchors,stop=stop))
    if not check:return dict(status='no_post_traffic')
    if check['status']!='retained':return check
    if check['through_b2']!=len(base):return dict(check,status='anchor_changed')
    review=ten.survived(db,pin,cut,stop,fixed)
    if review['not_invalidated']!=10:return dict(review,status='materials_lost')
    last=max(max(q.since,q.quote_since) for q in fixed)
    x=sum(q.wear for q in fixed)/10
    cost=sum(q.cost for q in fixed)
    g=sum(q.family==0 for q in fixed)
    # Freeze first-read groups without using future mappings or replacements.
    links=identity.Links([first])
    bad=paired.conflicts(first)
    bad |= accountcheck.collisions([first],links,bad)
    band,books=page_book(first,x,links,bad)
    pinned=dict(x=x,band=band,books=[b[:5] for b in books])
    repeated=repeat8.compare(first,second,pinned)
    if 'same_top5' not in repeated:return dict(status=repeated['status'])
    # Recheck for collisions across both reads. No combining orders or prices.
    rounds=[first,second]
    links=identity.Links(rounds)
    bad=paired.conflicts(*rounds)
    bad |= accountcheck.collisions(rounds,links,bad)
    reads=[]
    for r in rounds:
        _,book=page_book(r,x,links,bad)
        delays=[t[0]-last for t in r['stamps']]
        depth=list(map(len,book))
        timed=[n if dt>0 else None for n,dt in zip(depth,delays,strict=True)]
        reads.append(dict(request_after_quote_ms=delays,depth=depth,timed_depth=timed,
                          pressure=ten.rate(book,g,cost)[0] if min(delays)>0 and min(depth)>=5 else None))
    both=all(r['pressure'] is not None for r in reads)
    status=('two_reads' if both else 'second_only' if reads[1]['pressure'] else 'below_five')
    return dict(status=status,base_count=len(base),locked_mills=cost,mean_wear=str(x),
                span_ms=check['span_ms'],watermark_lag_ms=check['watermark_lag_ms'],
                reads=reads,two_full_reads=both,same_top5=repeated['same_top5'],
                same_top5_timed=both and min(repeated['same_top5'])==5,
                gap_activity=repeated['gap_activity'],common_gap_ms=repeated['common_gap_ms'])


def present(q):
    if 'reads' not in q:return '原十件的可见时间或字段未通过核对，不能确认两遍。'
    a,b=q['reads']
    n=a['timed_depth'].count(None)
    text=f'原十件报价齐备前或同毫秒发起的首遍请求有 {n} 页。复读账号组为 '
    text+=' / '.join(str(k) if k is not None else '未知' for k in b['timed_depth'])+'。'
    if b['pressure']:
        text+=f"复读撤首后第三笔压力估值 {b['pressure']['pressure_234_usd'][1]:+.2f} 美元。"
    if not q['two_full_reads']:text+='两遍未同时满足十件在场和各五组。'
    elif not q['same_top5_timed']:text+='两遍各有五组，原前五单未全部保留。'
    else:text+='两遍原前五单均通过字段核对。'
    return text+'只算一次观察，未确认成交或实收。'
