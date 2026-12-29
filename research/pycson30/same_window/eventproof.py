"""Conditional price sensitivity only. No event cause or event time inferred."""
from collections import Counter
import birthwindow as birth
import countproof, exitproof, later, orderchange, unitspan


def compare(prev, cur, j, old, new, cut, bounds):
    """A price move between two observations AND an in-cut order timestamp.
    These may describe different events. No inference of the edit time.
    """
    if not unitspan.unit(old) or not unitspan.unit(new):
        return 'not_unit'
    a,m=old
    b,n=new
    oid=a['oid']
    if (not oid or oid!=b['oid'] or a['order_type']!=b['order_type']
        or m.get('shop')!=n.get('shop') or not n.get('shop')
        or m['fee']!='nominal' or n['fee']!='nominal'):
        return 'unmatched'
    timing=orderchange.bracket(prev['changes'][j].get(oid),cur['changes'][j].get(oid),
        prev['stamps'][j][1],cut,cur['stamps'][j],bounds)
    moved=a['fen']!=b['fen']
    if moved:
        tag=prev['_fixed'][j].get(oid)
        if not tag or tag!=cur['_fixed'][j].get(oid):
            return 'terms_changed_or_missing'
        # Exempt price and the absolute fee, only after the invariant tag
        # and nominal fee checks on BOTH observations. Do not mutate either.
        check_old=(dict(a,fen=b['fen']),dict(m,tag=n['tag']))
    else:
        check_old=old
    if countproof.stable(check_old,new,set()):
        return 'unmatched'
    if timing!='inside':
        return 'price_without_tick' if moved else 'no_tick'
    if not moved:
        return 'tick_only'
    return 'up' if b['fen']>a['fen'] else 'down'


def measure(rounds,locked,paired):
    out=dict(cuts=[],confirmed_buyers=0,added_samples=0,real_ev_usd=None,
             expiry_inferred=False,execution_verified=False,used_for_selection=False,
             price_change_time_proven=False,actor_identified=False,
             scope='explicit_plus_null_unit_only')
    if len(locked)!=10 or not 2<=len(rounds)<=4:return out
    g=sum(x.family==0 for x in locked)
    cost=sum(x.cost for x in locked)
    ready=max(rounds[0]['material_end'],*(max(x.since,x.quote_since) for x in locked))
    if ready>rounds[0]['stop']:return out
    history=set()
    lanes={k:[] for k in ('new_only','new_or_price','including_tick_only')}
    carry={k:[set() for _ in range(4)] for k in lanes}
    for i,cur in enumerate(rounds[1:],1):
        prev=rounds[i-1]
        offers=cur.get('_exit_offers')
        if not offers or len(offers)!=4 or any(r.get('changes') is None for r in (prev,cur)):break
        bounds=paired.offset([s for r in rounds[:i+1] for s in r['stamps']])
        if bounds[0]>bounds[1]:break
        cut=ready if i==1 else max(prev['stop'],cur['material_end'])
        frames={k:[[] for _ in range(4)] for k in lanes}
        pages=[]
        for j,book in enumerate(offers):
            before,after=later.rows(prev,j),later.rows(cur,j)
            records=cur['_birth'][j]
            pair=prev['_birth'][j] if i==1 else None
            interval=(birth.joint(cut,prev,cur,j) if i==1 else
                      birth.limits(cut,cur['stamps'][j],birth.offset(cur)))
            next_ids={k:set() for k in lanes}
            counts=Counter()
            for offer in book:
                who,group,fen,key=offer
                if who[3]!='linked':continue
                if key is None:
                    counts['explicit']+=1
                    for f in frames.values():f[j].append(offer)
                    continue
                oid=key[0]
                old,new=before.get(oid),after.get(oid)
                if not unitspan.unit(new) or (i==1 and not unitspan.unit(old)):continue
                ident=(who,oid,key[1])
                seen=oid in history
                if seen:
                    reason=compare(prev,cur,j,old,new,cut,bounds)
                else:
                    reason=birth.classify(key,records,pair,interval,history,set(),set(),who)
                counts[reason]+=1
                for name in lanes:
                    allow=reason=='born'
                    if seen and ident in carry[name][j]:
                        allow=(name!='new_only' and reason in ('up','down') or
                               name=='including_tick_only' and reason=='tick_only')
                    if allow:
                        frames[name][j].append(offer)
                        next_ids[name].add(ident)
            for name in lanes:carry[name][j]=next_ids[name]
            pages.append(dict(sorted(counts.items())))
        for frame in ([prev,cur] if i==1 else [cur]):
            for ids in frame['_birth']:history.update(ids)
        row=dict(through=exitproof.LABELS[i-1],page_rows=pages)
        for name,seq in lanes.items():
            seq.append(frames[name])
            row[name]=unitspan.price(seq,g,cost)
        out['cuts'].append(row)
    return out
