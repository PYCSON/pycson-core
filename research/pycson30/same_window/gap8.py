"""Order-level evidence within the common gap. Does not certify freshness of a page."""
from collections import Counter
import birthwindow
import paired


def interval(prev,cur):
    # A full timestamp tick must lie strictly between sweeps under every
    # admissible common server-minus-local offset, never just between two
    # reads of an individual product. At C/D start after the new scan too.
    lo,hi=paired.offset(prev['stamps']+cur['stamps'])
    if lo>hi:return None
    a=max(prev['stop'],cur['material_end'],max(s[1] for s in prev['stamps']))
    b=min(s[0] for s in cur['stamps'])
    return a+hi+1,b+lo-1


def orders(r):
    return Counter(row['oid'] for p in r['pages'] for row,m in paired.by_order(p) if row['oid'])


def event(prev,cur,j,old,new,span,seen,old_ids,new_ids):
    r,m=old
    s,n=new
    a,b=r['oid'],s['oid']
    if not a or not b or old_ids[a]!=1 or new_ids[b]!=1:return 'ambiguous'
    if not (r['user']==s['user']==m['profile']==n['profile'] and
            m.get('shop') and m['shop']==n.get('shop')):return 'ambiguous'
    if a!=b:
        if b in seen:return 'known_order'
        info=cur['_birth'][j].get(b)
        return 'created' if birthwindow.grade(info,span)=='born' else 'untimed_replacement'
    if m['shown']==n['shown']:return 'flat'
    if (m['tag']!=n['tag'] or r['fen']!=s['fen'] or r['cond']!=s['cond'] or
        r['order_type']!=s['order_type'] or r['num']!=s['num']):return 'terms_changed'
    if not prev.get('changes') or not cur.get('changes'):return 'untimed_quantity'
    t=prev['changes'][j].get(a)
    u=cur['changes'][j].get(b)
    if not t or not u or u[0] is None or u[0]<=t[1] or not span[0]<=u[0]<=u[1]<=span[1]:
        return 'untimed_quantity'
    return 'quantity'


def measure(rounds,before,after,links,bad):
    """Use only already filtered ladders. Neither prices nor selection can change."""
    prev,cur=rounds[-2:]
    result=dict(added_samples=0,execution_verified=False,continuous_presence_proven=False,
                whole_book_refresh_proven=False,verified_buyers=0)
    span=interval(prev,cur)
    if span is None or span[0]>span[1]:return dict(result,status='clock_unresolved')
    if any(r['audit'].get('source_changed') or not r.get('supply_mode') or
           r['audit'].get('supply_pages')!=[True]*4 or
           r['audit']['order_clock']['status']!='bounded' for r in (prev,cur)):
        return dict(result,status='fields_unresolved')
    owners={}
    disputed=set()
    for rnd in rounds:
        for p in rnd['pages']:
            for row,m in paired.by_order(p):
                oid=row['oid']
                owner=(p['goods'],row['user'])
                if oid and owners.setdefault(oid,owner)!=owner:disputed.add(oid)
    seen=set().union(*(orders(r) for r in rounds[:-1]))
    old_ids,new_ids=orders(prev),orders(cur)
    counts=[]
    for j,(left,right) in enumerate(zip(before,after,strict=True)):
        if prev['pages'][j]['goods']!=cur['pages'][j]['goods']:
            return dict(result,status='product_mismatch')
        # A sixth bidder, even if active, cannot refresh the first five.
        current={s['user']:(s,n) for s,n in links.reduce([right])[0][:5]}
        c=Counter()
        for r,m in left[:5]:
            uid=r['user']
            if uid in bad or uid not in current:
                c['not_matched']+=1
                continue
            if r['oid'] in disputed or current[uid][0]['oid'] in disputed:
                c['ambiguous']+=1
                continue
            c[event(prev,cur,j,(r,m),current[uid],span,seen,old_ids,new_ids)]+=1
        counts.append(dict(c))
    active=[c.get('created',0)+c.get('quantity',0) for c in counts]
    return dict(result,status='measured',gap_ms=span[1]-span[0]+1,
                whole_second_slots=birthwindow.opportunities(span)['whole_seconds'],
                by_product=counts,active_groups=active,products_with_activity=sum(n>0 for n in active),
                all_five_each=len(active)==4 and min(active)==5)


def present(report):
    rows=report.get('follow',{}).get('original_eight',[])
    reads=[(r['through'],r.get('gap_activity')) for r in rows]
    if not reads:
        reads=[('B',report.get(k,{}).get('gap_activity')) for k in ('repeat8','ten_window')]
    labels=[]
    for label,g in reads:
        if not g:continue
        numbers=g.get('active_groups')
        labels.append(label+' '+('/'.join(map(str,numbers)) if numbers is not None else '未知'))
    if not labels:return ''
    return ' 原前五组中有间隔内新单或余量变化时间证据的组数为 '+'，'.join(labels)+'。未见变化不代表无人求购，不能据此确认成交。'
