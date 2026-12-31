"""Single-page Waxpeer screening. No order, account or item IDs in reports."""
from collections import Counter
import json
import re
import zlib
import cue, ten, repeat8, join, exposure
from verify import check

OUTPUTS=tuple('StatTrak™ '+s+' (Field-Tested)' for s in
              ('Glock-18 | Gold Toof','M4A1-S | Vaporwave','AWP | Wildfire','FAMAS | Commemoration'))
INPUTS=('StatTrak™ AUG | Death by Puppy (Field-Tested)',
        'StatTrak™ UMP-45 | Neo-Noir (Well-Worn)','StatTrak™ UMP-45 | Neo-Noir (Battle-Scarred)')
OWNER=re.compile(r'[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}')
FIELDS={'id','name','game','by','amount','filled','price','filters','allow_trade_locked'}
SHAPES=('missing','null','blank','integer','other','unverified','uuid')
KEYS=('public','own','conditional','invalid','plain','accounts','remaining')+tuple(
    prefix+k for prefix in ('before_','after_') for k in SHAPES)


def shape(r):
    if 'by' not in r:return 'missing'
    v=r['by']
    if v is None:return 'null'
    if type(v) is int:return 'integer'
    if type(v) is not str:return 'other'
    if not v.strip():return 'blank'
    if not OWNER.fullmatch(v) or len(set(v.lower().replace('-','')))<2:return 'unverified'
    return 'uuid'


def first_page(page,excluded,accepted=None):
    check(len(page)<=100 and len({r['id'] for r in page})==len(page))
    stats=[Counter(dict.fromkeys(KEYS,0)) for _ in OUTPUTS]
    groups=[set() for _ in OUTPUTS]
    for r in page:
        i=OUTPUTS.index(r['name'])
        s=stats[i]
        s['public']+=1
        tag=shape(r)
        s['before_'+tag]+=1
        if r['id'] in excluded:
            s['own']+=1
        elif (set(r)-FIELDS or r.get('game')!='csgo' or type(r.get('id')) is not int or r['id']<=0
              or type(r.get('allow_trade_locked')) is not bool or 'filters' not in r
              or type(r.get('amount')) is not int or type(r.get('filled')) is not int
              or not 0<=r['filled']<r['amount']<=250
              or type(r.get('price')) is not int or not 0<r['price']<10**9):
            s['invalid']+=1
            continue
        else:
            if tag=='uuid' and accepted is not None:accepted.append((i,r))
            if r['filters'] is not None:
                s['conditional']+=1
                continue
            s['plain']+=1
            s['after_'+tag]+=1
            if tag=='uuid':
                s['remaining']+=r['amount']-r['filled']
                groups[i].add(r['by'].lower())
    for s,g in zip(stats,groups):s['accounts']=len(g)
    return stats


def validate(stats,limit=100):
    check(type(stats) is list and len(stats)==4)
    for s in stats:
        check(set(s)==set(KEYS) and all(type(n) is int and 0<=n<=25000 for n in s.values()))
        check(s['public']==sum(s[k] for k in ('own','conditional','invalid','plain'))
              ==sum(s['before_'+k] for k in SHAPES))
        check(s['plain']==sum(s['after_'+k] for k in SHAPES))
        check(all(s['after_'+k]<=s['before_'+k] for k in SHAPES))
        check(s['accounts']<=s['after_uuid']<=s['remaining']<=s['after_uuid']*250)
    check(sum(s['public'] for s in stats)<=limit)


def identities(body,names):
    out=[{} for _ in OUTPUTS]
    seen=set()
    for n,oid,p,by,left in body['orders']:
        check(join.v.alias(oid) and oid not in seen)
        seen.add(oid)
        if by is None:continue
        check(join.v.alias(by) and type(left) is int and 1<=left<=250
              and type(p) is int and 0<p<10**9)
        out[OUTPUTS.index(names[n])][oid]=by
    return out


def assess(db,seq):
    """Use only the A/B prefix to choose eight. Exclude all failed brackets."""
    sid,start,stop,kind,packed=db.execute(
        'select sid,start_ms,end_ms,kind,packed from scan where seq=?',(seq,)).fetchone()
    check(kind=='bids')
    body=json.loads(zlib.decompress(packed))
    route=body.get('scope319',{})
    if 'focus4' not in route:return None
    stats=route['focus4']
    import focusgroups
    groups=route.get("first_groups")
    full=focusgroups.audit(stats,groups)
    depth=[s['accounts'] for s in stats]
    report=dict(session=sid,scan=seq,bid_start_ms=start,bid_end_ms=stop,products=list(OUTPUTS),
                first_page=stats,depth=depth,first_page_full=full,
                status='no_anchor',verified_buyers=0,net_ev_usd=None,execution_verified=False,
                continuous_presence_proven=False,fee_verified=False)
    if groups:
        check(start<=groups[0][1]<=groups[-1][2]<=stop)
        report.update(first_groups=groups,material_scope='previous_ids_rechecked')
        if 'link_counts' in route:
            reads,opens=route['link_counts']
            check(type(reads)is int and type(opens)is int and 1<=opens<=reads<=9)
            report['bid_link']=dict(requests=reads,connections=opens,reused=reads-opens)
    if route['round']<2 or seq<4:return report
    frames,key=cue.material_hash(db,seq-1)
    a,prior,b=frames
    old=json.loads(zlib.decompress(prior[6]))
    prev=old.get('scope319',{})
    names=dict(db.execute('select n,name from instrument'))
    if (b[1]!=sid or 'focus4' not in prev or prev['round']+1!=route['round']
        or prev['block']!=route['block'] or
        {names[int(k)] for k in body['book']}!=set(OUTPUTS)):return report
    focusgroups.audit(prev['focus4'],prev.get('first_groups'))
    if groups:
        report['group_trigger']=focusgroups.trigger(prev,groups,a,names)
    report.update(ask_start_ms=b[2],ask_end_ms=b[3])
    if 'bid_link' in report:
        report['bid_link']['margin_ms']=b[2]+30000-stop
    # Reserve one second for the documented public response cache.
    if not (b[3]-a[2]<=150000 and b[3]+1000<start<=stop<=b[2]+30000):
        return dict(report,status='clock_or_cache')
    if 'recheck' in route:
        import focusrecheck
        report['recheck']=focusrecheck.audit(db,frames,prev,route)
        report['recheck']['margin_ms']=b[2]+30000-stop
        report['material_scope']='previous_ids_rechecked'
    pin=cue.Pin(seq-1,sid,b[3],key)
    marker=db.execute("""select min(ms) from health h join session s on s.sid=h.sid
        where h.sid=? and kind='traffic' and value>0 and ms>? and ms<=s.heartbeat_ms""",
        (sid,stop)).fetchone()[0]
    if marker is None:return dict(report,status='waiting_traffic')
    last=a[2]
    for t,k,v in db.execute('select ms,kind,value from health where sid=? and ms between ? and ? order by ms,seq',
                           (sid,last,marker)):
        if k in join.BAD:return dict(report,status='interrupted')
        if k=='traffic':
            if not v or t-last>8000:return dict(report,status='gap')
            last=t
    left,right=identities(old,names),identities(body,names)
    for pages,trace in ((left,prev['focus4']),(right,stats)):
        check([len(set(q.values())) for q in pages]==[s['accounts'] for s in trace])
    # Prior orders never fill current depth. These are separate persistence counts.
    old_ids={k:(i,u) for i,page in enumerate(left) for k,u in page.items()}
    changed={k for i,page in enumerate(right) for k,u in page.items()
             if k in old_ids and old_ids[k]!=(i,u)}
    if changed:return dict(report,status='order_conflict')
    if a[3]+1000<prior[2] and prior[3]<=a[2]+30000 and prior[3]+1000<start:
        report.update(previous_start_ms=prior[2],previous_end_ms=prior[3],
            repeated_accounts=[len(set(l.values())&set(r.values())) for l,r in zip(left,right)],
            repeated_orders_by_account=[len({l[k] for k in l.keys()&r.keys()}) for l,r in zip(left,right)])
    lots,_=ten.material(db,pin,pin.end,supplements=True)
    counts=Counter(r.bucket for r in lots)
    base=[r for r in lots if r.base and counts[r.bucket]==1 and r.bucket[0] in
          {n.split(' (')[0] for n in INPUTS}]
    chosen=repeat8.pick_eight(base,*exposure.b.bounds(exposure.PR))
    report.update(available_at_B=len(base),watermark_ms=marker)
    if not chosen:return dict(report,status='no_eight')
    lost=ten.losses(db,pin,pin.end,stop,chosen)
    report.update(pinned_mills=sum(r.cost for r in chosen),retained=8-len(lost),
                  losses=dict(Counter(lost.values())))
    if lost:return dict(report,status='original_lost')
    if 'wear4' in route:
        import focuswear
        selected=[]
        report['wear_screen']=focuswear.screen(db,pin,stop,report,route,chosen,lots,selected=selected)
        if (groups or 'recheck' in route) and 'arrivals' in route:
            import focusarrival
            report['material_scope']='previous_and_new_ids_rechecked'
            report['arrivals']=focusarrival.report(route['arrivals'],frames,chosen,selected,join.read_frame)
        if 'pair4' in route:
            import focuspair
            report['pair4']=focuspair.assess(route['pair4'],start,stop,chosen,report['wear_screen'],groups)
            keys=join.read_frame('asks',b[5],b[6])
            diagnostic=None
            if 'midpoint' in route['pair4']:
                import focusmid
                focusmid.gate(report['pair4'],route['pair4']['midpoint'],b[2],keys,chosen,selected)
            if 'first_curve' in route['wear4']:
                import focusfloor
                diagnostic=focusfloor.attach(db,pin,stop,report,route,chosen,lots,keys)
            import focusflow
            focusflow.attach(report)
            if 'require_close' in route:
                import focusclose
                check(route['require_close'] is True and not (selected and diagnostic))
                focusclose.gate(report,route['pair4'].get('closing'),keys,chosen,selected or diagnostic or ())
                import anchor8
                anchor8.attach(report,route,chosen)
                import pagehold
                pagehold.attach(report,route['pair4'])
    return dict(report,status='screen_only' if min(depth)>=5 else 'depth_unproven')
