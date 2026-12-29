"""Whole-table order binding. Report aggregate quantities only, never raw aliases."""
from collections import defaultdict
import countproof
from verify import check,alias

def validate(p,q,prices):
    """Validate the wire proof again, without matching by display position."""
    proof=p.get('screen',{'kind':'legacy'})
    check(type(proof) is dict)
    mode=proof.get('kind')
    check(mode in ('legacy','price_only','time_unbound','partial_keys','buyer_conflict','remain_conflict','conflict','keyed'))
    obs=dict(kind=mode,order_bound=0,recovered_rows=0,remaining_verified=False)
    present=[x for group in prices.values() for x in group if x is not None]
    if mode!='keyed':
        check(set(proof)=={'kind'})
        check(all(len(set(nums))==1 for nums in prices.values()))
        if mode=='price_only':check(q['status']=='price_multiset')
        if mode in ('time_unbound','partial_keys','buyer_conflict','remain_conflict','conflict'):check(q['status']=='not_read')
        if q['status']=='price_multiset':
            check(len(present)==q['unique'] and 0<=q['positive']-sum(x>0 for x in present)<=q['ambiguous'])
        else:check(not present)
        return obs
    check(set(proof) in ({'kind','cells'},{'kind','cells','actions','template'}) and q['status']=='price_multiset')
    rows=p['diagnostic']['rows']
    cells=proof['cells']
    check(type(cells) is list and 0<len(cells)==len(rows)==len(present))
    index={}
    for cell in cells:
        check(type(cell) is list and len(cell)==3)
        oid,fen,n=cell
        check(alias(oid) and oid not in index and type(fen) is int and 0<fen<=999999999
              and type(n) is int and 0<=n<=1000000)
        index[oid]=(fen,n)
    by_price=defaultdict(list)
    for r,m in zip(rows,p['paired'],strict=True):
        check(r['oid'] and index.pop(r['oid'],None)==(r['fen'],m['shown']))
        by_price[r['fen']].append(countproof.row_value(r,m))
    check(not index)
    tied=sum(len(v) for v in prices.values() if len(set(v))>1)
    check(tied==q['ambiguous'] and q['positive']==sum(x>0 for x in present))
    # Reconstruct each of the four original unordered DOM counters.
    for name,cols in [('num',(0,)),('real',(1,)),('unfilled',(0,1,2)),('unfrozen',(0,2))]:
        hits=0
        for group in by_price.values():
            if any(v[j] is None for v in group for j in cols):continue
            expected=sorted(v[cols[0]]-sum(v[j] for j in cols[1:]) for v in group)
            if expected==sorted(v[3] for v in group):hits+=len(group)
        check(hits==q[name])
    if 'actions' in proof:
        check(proof['template'] in ('matches_archive','absent','unknown','ambiguous'))
        actions=proof['actions']
        check(type(actions) is list and len(actions)==len(rows))
        owners={}
        for pair in actions:
            check(type(pair) is list and len(pair)==2)
            oid,user=pair
            check(alias(oid) and oid not in owners and (user is None or alias(user)))
            owners[oid]=user
        seen=set()
        own=linked=distinct_zero=diff=positive=0
        for r,m in zip(rows,p['paired'],strict=True):
            check(r['oid'] in owners)
            uid=owners[r['oid']]
            n,b,f,q=countproof.row_value(r,m)
            check(None not in (n,b,f,q) and n>0 and min(b,f)>=0 and n-b-f==q)
            if uid is None:
                own+=1
                continue
            check(r['user'] and uid==m['profile'])
            linked+=int(r['link']=='linked')
            seen.add(uid)
            positive+=int(q>0)
            distinct_zero+=int(b==0 and q>0)
            diff+=int(len({n,b,q})==3)
        # Text alone is never enough. Every supplied row also matches the action and response.
        obs['supply']=dict(template=proof['template'],buttons=len(rows)-own,excluded_cancel=own,
                profile_ids=len(seen),direct_link=linked,positive_display=positive,
                zero_real_positive_display=distinct_zero,three_distinct=diff,
                buyer_confirmed=False,remaining_verified=False)
    obs.update(order_bound=len(rows),recovered_rows=tied)
    return obs

def audit(pages,results):
    """Intersect six *display* explanations on matched orders, before pricing.
    A tie group can have the right multiset and the wrong order-by-order mapping.
    Test even frozen rows as negative evidence; do not treat them as depth.
    """
    fits=set(countproof.RULES)
    tested=split=opposed=neither=invalid=dispute=separate=0
    for p,x in zip(pages,results,strict=True):
        if x['kind']!='keyed':continue
        for r,m in zip(p['diagnostic']['rows'],p['paired'],strict=True):
            v=countproof.row_value(r,m)
            if None in v or v[0]<=0 or max(v[1:])>v[0]:
                invalid+=1;continue
            ok=countproof.fits(v)
            tested+=1
            if len(ok)<len(countproof.RULES):split+=1
            n,b,f,_=v
            dispute+=int(b+f>0)
            separate+=int(n>=b+f and len({n,b,n-b-f})==3)
            if v[1]!=v[0]-v[1]-v[2]:
                opposed+=1
                if not ok.intersection(('real','num_minus_both')):neither+=1
            fits.intersection_update(ok)
    return dict(pages=results,matched_rows=sum(x['order_bound'] for x in results),
                same_price_recovered=sum(x['recovered_rows'] for x in results),
                tested_rows=tested,unusable_counts=invalid,discriminating_rows=split,
                real_vs_unfilled_distinguishable=opposed,neither_of_two=neither,
                total_vs_unfilled_distinguishable=dispute,three_distinct_feasible_predictions=separate,
                consistent_display_rules=sorted(fits) if tested else None,
                remaining_verified=False,buyer_confirmed=False)

def chain(rounds,follow):
    """One B decision. Repeated order IDs count once, never as extra samples.
    Require complete four-page evidence for an additional stress diagnostic.
    Do not infer that the number displayed is a fillable quantity.
    """
    modes=[]
    ids=set()
    splits=set()
    totals=set()
    three=set()
    fits=set(countproof.RULES)
    tested=0
    for rnd in rounds:
        report=rnd['audit'].get('order_screen',{})
        modes.append(sum(x['kind']=='keyed' for x in report.get('pages',[])))
        rules=report.get('consistent_display_rules')
        if rules is not None:
            fits.intersection_update(rules)
            tested+=1
        for p in rnd['pages']:
            if p.get('screen',{}).get('kind')!='keyed':continue
            for r,m in zip(p['diagnostic']['rows'],p['paired'],strict=True):
                ids.add(r['oid'])
                n,b,f,q=countproof.row_value(r,m)
                if None not in (n,b,f,q) and 0<n and max(b,f,q)<=n:
                    if b!=n-b-f:splits.add(r['oid'])
                    if b+f>0:totals.add(r['oid'])
                    if n>=b+f and len({n,b,n-b-f})==3:three.add(r['oid'])
    pressure=None
    if (modes==[4]*4 and follow['observation_complete'] and
        follow['timed_identity_stress'] is not None and tested==4 and
        fits.intersection(('real','num_minus_both'))):
        checks=[x['current_aligned'].get('order_bound_both') for x in follow['audit']['reads']]
        pressure=bool(follow['timed_identity_stress'] and len(checks)==4 and
                      all(c and c['pressure'] and c['pressure']['pressure_line_stress'] for c in checks))
    return dict(bound_pages_per_read=modes,distinct_orders=len(ids),
                distinct_orders_separating_real_and_unfilled=len(splits),
                distinct_orders_separating_total_and_unfilled=len(totals),
                distinct_orders_with_three_feasible_predictions=len(three),
                possible_display_rules=sorted(fits) if tested else None,
                order_bound_pressure_stress=pressure,
                remaining_verified=False,buyer_confirmed=False,execution_verified=False)


def pin_mode(rnd,first=None):
    # Read one mechanism throughout. A page without all keys must not fall
    # back to the old display model on a later pass.
    if first is not None:
        if first.get('supply_mode')==rnd.get('supply_mode'):return
        rnd['audit']['source_changed']=True
        for page in rnd['pages']:
            for m in page['paired']:m['supply_block']=True
        return
    flags=['actions' in p.get('screen',{}) for p in rnd['pages']]
    if not any(flags):return
    rnd['supply_mode']=True
    rnd['audit']['supply_pages']=flags
    rnd['audit']['quantity_basis']='action_and_display_equal_num_minus_real_minus_frozen'
    for p,status in zip(rnd['pages'],rnd['audit']['order_screen']['pages'],strict=True):
        info=status.get('supply',{})
        # Without local template text, require a row distinguishing the three
        # hypotheses in this very table. Never inherit a previous read's formula.
        evidence=info.get('template')=='matches_archive' or (
            info.get('template')=='absent' and info.get('three_distinct',0)>0)
        if info:info['display_model_supported']=evidence
        owners=dict(p.get('screen',{}).get('actions',[]))
        for r,m in zip(p['diagnostic']['rows'],p['paired'],strict=True):
            if r['oid'] in owners and owners[r['oid']] is None:m['cancel_action']=True
            if owners.get(r['oid']) is None or rnd['audit']['order_clock']['status']!='bounded':
                m['supply_block']=True
            else:
                m['supply_match']=True
                m['display_supported']=evidence

def repeat(first,second,locked,links,bad,by_order,reason,eligible):
    """Non-pricing evidence. Nested buyer ID is emitted by the same template,
    not an independent lookup. Preserve raw/profile mismatch as a blocker.
    """
    import bands,exposure,windowproof
    base=bands.bounds(exposure.PR)
    mapping=bands.mapping(exposure.PR)
    x=sum(r.wear for r in locked)/10
    counts={k:[] for k in ('bound_groups','direct_profile','time_and_profile','all_fields',
                            'three_predictions','null_expiry','profile_mismatch')}
    for p,q in zip(first['pages'],second['pages'],strict=True):
        right={r['oid']:(r,m) for r,m in by_order(q) if m.get('supply_match')}
        seen={k:set() for k in counts}
        for r,m in by_order(p):
            if not m.get('supply_match') or not eligible(r,m,bad):continue
            span=bands.intersection(r['cond'],mapping[p['goods']],base)
            if not span or not span[0]<=x<span[1]:continue
            pair=right.get(r['oid'])
            if reason(r,m,pair,bad):continue
            s,t=pair
            if m.get('shop')!=t.get('shop') or r['link']!=s['link']:continue
            group=links.group[r['user']]
            seen['bound_groups'].add(group)
            if len({r['num'][1],r['real'][1],m['shown']})==3:seen['three_predictions'].add(group)
            if r['expiry'][0]==s['expiry'][0]=='null':seen['null_expiry'].add(group)
            if r['link']!='linked':
                seen['profile_mismatch'].add(group)
                continue
            seen['direct_profile'].add(group)
            if r['time_ok'] and s['time_ok']:seen['time_and_profile'].add(group)
            if not windowproof.missing(r,m) and not windowproof.missing(s,t):seen['all_fields'].add(group)
        for k in counts:counts[k].append(len(seen[k]))
    return dict(**counts,used_in_selection=False,independent_buyers_verified=False,independent_samples_added=0)
