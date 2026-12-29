"""Current response clock bounds. A creation time is not an expiry time."""
from collections import Counter
from verify import check

NULL=['null','unknown','unknown']

def _fields(r,m,stamp):
    a,b,d=stamp
    tm=m['tm']
    check(type(tm) is list and len(tm)==2)
    born,ttl=tm
    for field,val in (('created',born),('expiry',ttl)):
        typ,unit,state=r[field]
        if unit not in ('s','ms'):
            check(val is None)
            continue
        check(typ in ('integer','decimal') and type(val) is int)
        if field=='created':
            check(-45001<=val<=1001 and state==('past' if val<=1000 else 'ahead'))
            if unit=='s' and -45001<val<1001:check((d+val)%1000==0)
        else:
            check(0<=val<=60001 and state==('expired' if not val else 'near' if val<=30000 else 'future'))
            if unit=='s' and 0<val<60001:check((b+val)%1000==0)
    return born,ttl

def audit(pages,end,offset,by_order):
    # HTTP Date represents [d,d+999] in server milliseconds, and was made
    # during [a,b] on the local clock. Use only THIS sweep's offset interval.
    lo,hi=offset
    instrumented={('tm' in m) for page in pages for r,m in by_order(page)}
    check(len(instrumented)<=1)
    timed=instrumented=={True}
    born_here=set();fresh_null=set()
    out=[]
    for p in pages:
        a,b,d=p['stamp']
        c=Counter()
        for r,m in by_order(p):
            c['rows']+=1
            null=r['expiry']==NULL
            if null:c['null_expiry']+=1
            c['expiry_'+r['expiry'][0]+'_rows']+=1
            if timed:
                birth,left=_fields(r,m,p['stamp'])
            else:
                birth=None
                left=m['expires_ms']-b if m.get('expires_ms') is not None else None
            if lo>hi:continue
            if birth is not None and (birth>999 or d+birth>b+hi):
                c['creation_after_response']+=1
                m['clock_block']=True
                continue
            if r['time_ok']:
                c['local_time_pass']+=1
                if left is None:
                    c['legacy_unchecked']+=1
                elif left<=30000+max(0,hi):
                    # Do not promote local failures even when the server is behind.
                    c['under_30s_not_excluded']+=1
                    m['clock_block']=True
                    continue
                else:c['explicit_guard_pass']+=1
            if null and not timed:c['null_legacy_unknown']+=1
            if not timed or birth is None or not r['oid'] or not r['active']:continue
            # The lower endpoint of the reported creation second has to be
            # later than the latest possible server time at material cut.
            if birth>-45001 and d+birth>end+hi:
                born_here.add(r['oid'])
                c['created_after_material_end']+=1
                if null:
                    c['null_created_after_material_end']+=1
                    fresh_null.add(r['oid'])
            elif null and birth>-45001 and d+birth+(999 if r['created'][1]=='s' else 0)>end+lo:
                c['null_creation_boundary_unknown']+=1
        out.append(dict(c))
    return dict(status='clock_conflict' if lo>hi else 'bounded' if timed else 'legacy_or_empty',
            offset_ms=[lo,hi],pages=out,verified_expiry_from_null=False,
            server_freshness_proven=False),born_here,fresh_null

def bracket(first,second,locked,links,bad,by_order,reason,eligible):
    """Count-only on the original locked wear. Never supplies candidate prices."""
    import bands,exposure,windowproof
    x=sum(r.wear for r in locked)/10
    bounds=bands.bounds(exposure.PR);mapping=bands.mapping(exposure.PR)
    levels=('strict_repeat','strict_or_null_repeat','strict_or_recent_null_repeat')
    depth={k:[] for k in levels}
    recent=[];raw=[];unresolved=[]
    for p,q in zip(first['pages'],second['pages'],strict=True):
        check(p['goods']==q['goods'])
        index={r['oid']:(r,m) for r,m in by_order(q) if r['oid']}
        seen={k:set() for k in levels}
        new=set();unpriced=set();repeat=set()
        for r,m in by_order(p):
            if not eligible(r,m,bad):continue
            span=bands.intersection(r['cond'],mapping[p['goods']],bounds)
            if not span or not span[0]<=x<span[1]:continue
            oid=r['oid'];item=index.get(oid)
            if reason(r,m,item,bad):continue
            s,t=item
            if m.get('shop')!=t.get('shop'):continue
            key=links.group[r['user']]
            null=r['expiry']==s['expiry']==NULL
            if null:repeat.add(key)
            # No lending evidence across rows or using n=real as proof of
            # remaining quantity. Recheck every non-time field at both ends.
            if not all(windowproof.missing(a,z)==(2 if null else 0) and
                       a['num'][1]-a['real'][1]-a['frozen'][1]>=1
                       for a,z in ((r,m),item)):continue
            seen['strict_or_null_repeat'].add(key)
            if not null:
                seen['strict_repeat'].add(key)
                seen['strict_or_recent_null_repeat'].add(key)
            elif oid in first['fresh_null'] and oid in second['fresh_null']:
                new.add(key)
                seen['strict_or_recent_null_repeat'].add(key)
            else:unpriced.add(key)
        for k in levels:depth[k].append(len(seen[k]))
        raw.append(len(repeat));recent.append(len(new));unresolved.append(len(unpriced))
    return dict(original_wear=str(x),depth=depth,
        missing={k:sum(max(0,5-n) for n in v) for k,v in depth.items()},
        visible_null_repeat_groups=raw,new_null_otherwise_complete=recent,
        unanchored_null_otherwise_complete=unresolved,used_in_selection=False,
        assumed_null_expiries=0,continuous_presence_proven=False,independent_samples_added=0)
