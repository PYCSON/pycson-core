"""Observe how one displayed count moves. No order identifiers leave this module.
Only called within ONE validated in-memory session. Never builds a price book.
"""
from collections import Counter, defaultdict
from itertools import pairwise

LABELS=('B1','B2','C','D')
RULES=('num','real','num_minus_real','num_minus_frozen','num_minus_both','real_minus_frozen')

def predictions(n,r,f):
    return (n,r,n-r,n-f,n-r-f,r-f)

def fits(a):
    return {k for k,p in zip(RULES,predictions(*a[:3])) if p==a[3]}

def row_value(r,m):
    n,b,f=(r[k][1] for k in ('num','real','frozen'))
    return n,b,f,m['shown']

def usable(r,m):
    # Even a frozen order may help to falsify a *presentation* formula.
    # It can never supply a buyer to the solver. A null expiry is labelled
    # separately and is never used as evidence of a live order.
    if m.get('supply_block'):return 'action_excluded'
    if m.get('clock_block'):return 'clock_uncertain'
    if not r['user'] or not m['profile'] or r['link'] not in ('linked','mismatch'):
        return 'identity_unknown'
    if r['order_type'] not in ('text','integer','prefixed'):return 'order_unknown'
    if not r['active'] or not r['fen'] or r['created'][2]!='past':return 'inactive'
    if r['expiry'][2]!='future' and r['expiry']!=['null','unknown','unknown']:return 'expiry_problem'
    if r['cond'][0] not in ('none','wear') or (r['cond'][0]=='wear' and r['cond'][1] is None):
        return 'unknown_conditions'
    n,b,f,q=row_value(r,m)
    if q is None:return 'unattributed'
    if None in (n,b,f) or n<1 or b>n or f>n or q>n:return 'quantity_problem'

def stable(left,right,bad):
    r,m=left
    s,t=right
    if r['user'] in bad or s['user'] in bad:return 'identity_conflict'
    reason=usable(r,m) or usable(s,t)
    if reason:return reason
    if r['user']!=s['user'] or m['profile']!=t['profile'] or r['link']!=s['link']:
        return 'identity_changed'
    if r['fen']!=s['fen']:return 'price_changed'
    if r['cond']!=s['cond'] or any(m.get(k)!=t.get(k) for k in
          ('tag','fee','pay','cool','expires_ms')):return 'terms_changed'
    if any(r[k][0]!=s[k][0] for k in ('num','real','frozen')):return 'type_changed'

def series(rounds,bad):
    result=_compare(rounds,bad,False)
    if result['status']!='clock_conflict':
        result['linked_future_only']=_compare(rounds,bad,True)
    return result

def _compare(rounds,bad,exact):
    # Caller checks request order, clock intersection, unique pages per pass,
    # same material session, and common alias scope. No stitching across sessions.
    if not 2<=len(rounds)<=4:raise ValueError('need two to four reads')
    owners=defaultdict(set)
    indexes=[]
    for rnd in rounds:
        group={}
        for p in rnd['pages']:
            idx=group[p['goods']]={}
            for r,m in zip(p['diagnostic']['rows'],p['paired'],strict=True):
                oid=r['oid']
                if not oid:continue
                owners[oid].add((p['goods'],r['user'],m['profile']))
                if oid in idx:raise ValueError('duplicate order')
                idx[oid]=(r,m)
        indexes.append(group)
    clocks=[s for rnd in rounds for s in rnd['stamps']]
    if (max(d-b for a,b,d in clocks)>min(d+999-a for a,b,d in clocks) or
        any(max(x[1] for x in a['stamps'])>=min(x[0] for x in b['stamps']) or
            max(x[2] for x in a['stamps'])>=min(x[2] for x in b['stamps'])
            for a,b in pairwise(rounds))):
        return dict(status='clock_conflict',remaining_verified=False)
    seen=set();matched=set();changed=set();changed_real=set();people=set()
    rules=set(RULES);moving=set(RULES);levels=set(RULES)
    transitions=[];directions=Counter(); dropped=Counter(); distinct=Counter()
    example={};incomplete=set()
    for i,(before,after) in enumerate(pairwise(indexes)):
        if before.keys()!=after.keys():raise ValueError('different products')
        flow=Counter();per_page=[]
        for g,left in before.items():
            right=after[g]
            flow['order_disappeared']+=len(left.keys()-right.keys())
            flow['new_order']+=len(right.keys()-left.keys())
            used=0
            # Order matching is by product and session-local ID, never by price,
            # row position, display name or the available set of replacement rows.
            for oid in left:
                if oid not in right:continue
                reason=stable(left[oid],right[oid],bad)
                if not reason and len(owners[oid])!=1:reason='owner_conflict'
                if not reason and exact and not all(r['link']=='linked' and r['time_ok']
                        for r,m in (left[oid],right[oid])):
                    reason='nonexact_profile_or_expiry'
                if reason:
                    dropped[reason]+=1
                    continue
                r,m=left[oid];s,t=right[oid]
                matched.add(oid)
                if not (r['time_ok'] and s['time_ok'] and r['link']=='linked'):
                    incomplete.add(oid)
                a=row_value(r,m);z=row_value(s,t)
                levels.intersection_update(fits(a)&fits(z))
                if a==z:
                    flow['unchanged']+=1
                    continue
                key=(oid,m['tag'],r['fen'],*sorted((a,z)))
                if key in seen:
                    flow['repeat_or_reverse']+=1
                    continue
                seen.add(key);changed.add(oid);people.add(r['user']);used+=1
                dn,dr,df,dq=(y-x for x,y in zip(a,z))
                if dr:changed_real.add(oid)
                if dr and not dn and not df:
                    kind='real_only'
                    directions['same' if dq==dr else 'opposite' if dq==-dr else
                               'flat' if dq==0 else 'other']+=1
                elif df and not dn and not dr:kind='frozen_only'
                elif dn and not dr and not df:kind='num_only'
                elif dn or dr or df:kind='multiple'
                else:kind='display_only'
                distinct[kind]+=1
                both=fits(a)&fits(z)
                delta={name for name,p in zip(RULES,predictions(dn,dr,df)) if p==dq}
                moving.intersection_update(delta)
                rules.intersection_update(both)
                if kind not in example:
                    example[kind]=dict(delta=[dn,dr,df,dq],both_levels=sorted(both))
            per_page.append(used)
        transitions.append(dict(pair=LABELS[i]+'-'+LABELS[i+1],distinct_by_product=per_page,
                                **flow))
    consistent=sorted(levels) if matched else None
    if not changed:status='no_change' if matched else 'no_match'
    elif not levels:status='inconsistent'
    elif len(levels)==1 and len(rules)==1:status='one_display_rule'
    else:status='unresolved'
    return dict(status=status,reads=len(rounds),matched_orders=len(matched),
        matched_without_exact_profile_or_expiry=len(incomplete),
        changed_orders=len(changed),changed_account_aliases=len(people),
        real_changed_orders=len(changed_real),distinct_transitions=len(seen),
        real_only_directions=dict(directions),kinds=dict(distinct),sample_delta=example,
        excluded_pair_counts=dict(dropped),transitions=transitions,
        compatible_deltas=sorted(moving) if changed else None,
        compatible_changed_endpoints=sorted(rules) if changed else None,
        compatible_all_endpoints=consistent,remaining_verified=False,
        independent_samples_added=0,used_in_selection=False)
