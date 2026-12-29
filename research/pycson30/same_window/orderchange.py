"""Read-only tests for changes to one bid. No timestamp implies settlement.
Never use this diagnostic to select, reprice, or backfill a missing bid.
"""
from collections import Counter
from verify import check
import retained

CATEGORIES={'missing','null','blank','zero','invalid','older','before_creation','after_date'}
def extract(pages,audit):
    """Validate panel evidence; strip it before ordinary equality comparisons.
    Absolute intervals live only in this observation, never in Reports.
    """
    kinds={'ut' in m for p in pages for m in p['paired']}
    check(len(kinds)<=1)
    if kinds!={True}:return None
    data=[]; counts=[]
    for page in pages:
        d=page['stamp'][2]
        count=Counter(); page_data={}
        for r,m in zip(page['diagnostic']['rows'],page['paired'],strict=True):
            pair=m.pop('ut')
            check('tm' in m and type(pair) is list and len(pair)==2)
            k,v=pair
            check(type(k) is str)
            if k in CATEGORIES:
                check(v is None)
                # A clipped old observation still bounds a NEW precise tick.
                # Never compare two old observations as if they were equal.
                span=(None,d-240001+999) if k=='older' else None
            else:
                check(k in ('s','ms') and type(v) is int and -240000<=v<=999)
                t=d+v
                check(k=='ms' or t%1000==0)
                span=(t,t+(999 if k=='s' else 0))
            count[k]+=1
            key=r['oid']
            if key:page_data[key]=span if key not in page_data else None
        counts.append(dict(count));data.append(page_data)
    audit['update_fields']=counts
    return data

def bracket(old,new,prior_end,cut,stamp,offset):
    """Classify time independently of quantity. A whole server tick must fit
    after the latest possible cut and before the earliest response generation.
    Server and order clocks are assumed to have the same scale for this test.
    """
    if old is None or new is None:return 'unknown_time'
    low,high=offset
    a,b,d=stamp
    if low>high:return 'clock_conflict'
    if old[0] is not None and old[0]>prior_end+high:return 'previous_after_response'
    if new[0] is None:return 'older'
    if new[0]>min(d+999,b+high):return 'after_response'
    if old[0] is None:
        if new[0]<=old[1]:return 'overlap'
    elif new[1]<old[0]:return 'backward'
    if new==old:return 'same_time'
    if new[0]<=old[1]:return 'overlap'
    first=max(prior_end,cut)+high
    last=max(d,a+low)
    if new[1]<=max(prior_end,cut)+low:return 'before_cut'
    if new[0]<=first or new[1]>last:return 'edge'
    return 'inside'

def slots(prior_end,cut,stamp,offset):
    """How many whole integer seconds could possibly pass this exact guard?"""
    lo,hi=offset
    if lo>hi:return 0
    first=(max(prior_end,cut)+hi)//1000+1
    last=(max(stamp[2],stamp[0]+lo)-999)//1000
    return max(0,last-first+1)

def compare(rounds,index,books,base,missing,role,paired):
    """Private join on order+product+buyer; the output contains counts only."""
    prev,cur=rounds[-2:]
    a,b=prev['pages'][index],cur['pages'][index]
    check(a['goods']==b['goods'])
    old,new=prev.get('changes'),cur.get('changes')
    offsets=paired.offset([s for rnd in rounds for s in rnd['stamps']])
    cut=max(cur['material_end'],prev['stop'])
    enabled=(old is not None and new is not None and offsets[0]<=offsets[1] and
       all(r.get('supply_mode') and r['audit']['order_clock']['status']=='bounded' and
           r['audit'].get('supply_pages',[False]*4)[index] and not r['audit'].get('source_changed')
           for r in (prev,cur)))
    counter=Counter()
    cross=Counter()
    observed=set(); timed=set(); updates={}
    def key(row,meta):
        return (row['oid'],row['user'],meta['profile'],meta.get('shop'),row['link'])
    lookup={r['oid']:(r,m) for r,m in paired.by_order(a) if r['oid']}
    for s,n in paired.by_order(b):
        oid=s['oid']
        t=lookup.get(oid)
        if t is None:
            counter['new_or_missing_order']+=1
            continue
        r,m=t
        counter['same_order']+=1
        if key(r,m)!=key(s,n) or base(r,m) or base(s,n):
            counter['identity_or_terms_ineligible']+=1
            continue
        if not (m.get('display_supported') and n.get('display_supported')):
            counter['quantity_model_unknown']+=1
            continue
        if r['fen']!=s['fen'] or m['tag']!=n['tag'] or r['cond']!=s['cond']:
            counter['price_or_terms_changed']+=1
            continue
        # A changed total is a different type of quantity change. Frozen
        # orders are already excluded by the common order eligibility test.
        if r['num'][1]!=s['num'][1]:
            counter['total_changed']+=1
            continue
        before,after=m['shown'],n['shown']
        moved=before!=after
        if moved:
            observed.add(oid)
            counter['less_remaining' if after<before else 'more_remaining']+=1
        time=bracket(old[index].get(oid),new[index].get(oid),a['stamp'][1],cut,b['stamp'],offsets) if enabled else 'unavailable'
        cross[('changed_' if moved else 'flat_')+time]+=1
        if moved and enabled:
            updates[oid]=(old[index].get(oid),new[index].get(oid))
        if moved and time=='inside':
            timed.add(oid)
            if role(s,n)=='equal':counter['direct_with_change']+=1
            if s['expiry'][0]=='null':counter['null_expiry_with_change']+=1
            if not missing(t) and not missing((s,n)):counter['other_fields_present']+=1
    def seats(label,book):
        bids=book[:5]
        # Memory only. Track the exact B2 orders in this product's five
        # selected groups. A new top-five arrival cannot carry another
        # order's evidence forward. B1->B2 changes cannot enter this set.
        initial=len(rounds)==2
        prior=prev.get('_update_seats',{}).get((index,label),{})
        selected={key(r,m):i for i,(r,m) in enumerate(bids)}
        kept=(selected if initial else
              {k:i for k,i in prior.items() if k in selected and k[0] in timed})
        cur.setdefault('_update_seats',{})[(index,label)]=kept
        count=None if initial else len(kept)
        fallback=None if initial else sum(i>=2 for i in kept.values())
        return dict(seats=len(bids),b2_slots_changed_every_followup=count,
            b2_after_leader_234_changed_every_followup=fallback,
            quantity_changed=sum(r['oid'] in observed for r,m in bids),
            time_and_quantity=sum(r['oid'] in timed for r,m in bids),
            after_leader_234=sum(r['oid'] in timed for r,m in bids[2:5]))
    cur.setdefault('_timed_moves',{})[index]=timed
    direct=seats('direct',books[0]);mapped=seats('mapped',books[1])
    retained.track(prev,cur,index,books,key,updates,enabled,offsets,bracket)
    return dict(goods=a['goods'],available=enabled,whole_second_slots=slots(a['stamp'][1],cut,b['stamp'],offsets),
        pair_counts=dict(counter),matched_changes=dict(cross),quantity_changes=len(observed),
        time_and_quantity_changes=len(timed),direct=direct,mapped=mapped)

def summary(pages):
    """Page movement is neither per-buyer evidence nor an execution test."""
    def held(label):
        values=[p[label]['b2_slots_changed_every_followup'] for p in pages]
        return None if None in values else sum(values)
    return dict(pages=pages,measured_pages=sum(p['available'] for p in pages),
          pages_with_bounded_change=sum(bool(p['time_and_quantity_changes']) for p in pages),
          mapped_top5_slots=sum(p['mapped']['seats'] for p in pages),
          mapped_top5_with_change=sum(p['mapped']['time_and_quantity'] for p in pages),
          direct_top5_slots=sum(p['direct']['seats'] for p in pages),
          direct_top5_with_change=sum(p['direct']['time_and_quantity'] for p in pages),
          direct_b2_changed_every_followup=held('direct'),
          mapped_b2_changed_every_followup=held('mapped'),
          fresh_book_proven=False,expiry_inferred=False,independent_samples_added=0,
          used_in_selection=False,used_in_pricing=False,confirmed_buyers=0)

def close(cuts):
    """Do not silently substitute C for a failed D, or missing clocks for zero."""
    complete=([c['through'] for c in cuts]==['B2','C','D'] and
              all(c['original_8_or_9'] and c['all_pages_bound'] and
                  c['order_changes']['measured_pages']==4 for c in cuts))
    last=cuts[-1]['order_changes'] if complete else {}
    return dict(completed_reads=complete,
        direct_b2_slots=cuts[0]['order_changes']['direct_top5_slots'],
        mapped_b2_slots=cuts[0]['order_changes']['mapped_top5_slots'],
        same_direct_orders_with_movement_in_C_and_D=last.get('direct_b2_changed_every_followup'),
        same_mapped_orders_with_movement_in_C_and_D=last.get('mapped_b2_changed_every_followup'),
        independent_samples_added=0,verified_fresh_ladders=0,execution_verified=False)
