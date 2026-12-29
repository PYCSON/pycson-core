"""Conditional timing evidence for the locked ten. Never a price or a solver input.

All IDs, event rows and per-order sets are memory-only. Even ten new receipts
are local observations, not an uninterrupted stock guarantee.
"""
import struct
from collections import Counter
from verify import check, number
from join import TRADE


def freeze(rows, lots, end):
    """Snapshot of the original lots' updates that already exist at precheck.
    Called again after the read. A newly inserted backdated row cannot help.
    """
    out=set()
    for row in rows:
        t,k,n,kind,p,w,delivery,paint,seq=row
        lot=lots.get(k)
        if (lot is None or kind!='update' or not number(t) or t>end or
            type(seq) is not int or n!=lot.n or not number(p) or p>lot.cost or
            delivery not in TRADE or
            (paint is not None and lot.paint is not None and paint!=lot.paint)):
            continue
        if w is not None and (type(w) not in (float,int) or not 0<=w<=1 or
                              struct.pack('f',w)!=lot.bucket[1]):
            continue
        out.add(tuple(row))
    return frozenset(out)


def prepare(locked,decision,previous,scan_end,last,pre,post,prior_selected):
    """One fixed interval for all products; no search over outcomes.

    Count only immutable receipts already visible before reading the pages.
    Never start before the original ten, the previous read, or the 30s limit.
    """
    check(len(locked)==10 and len({r.key for r in locked})==10)
    check(decision<=previous<scan_end<=last<=scan_end+30000)
    origin=max(decision,previous,*(max(r.since,r.quote_since) for r in locked))
    check(origin<=scan_end)
    floor=max(origin,last-30000)
    common=pre & post
    first={};ids=set(); discarded=Counter()
    owners={r.key for r in locked}
    for row in common:
        t,k,_,_,_,wear,_,_,seq=row
        check(k in owners)
        if t<=origin or t<floor or t>=scan_end:
            discarded['outside']+=1
            continue
        ids.add(k)
        if wear is None:
            discarded['missing_wear']+=1
            continue
        if k not in first or (t,seq)<(first[k][0],first[k][-1]):
            first[k]=row
    chosen=frozenset(first.values()) if len(first)==10 else frozenset()
    cut=max((row[0] for row in chosen),default=scan_end)
    check(floor<=cut<=scan_end)
    prior_ok=prior_selected<=post
    return dict(cuts={'snapshot':scan_end,'ten_updates':cut,'if_uninterrupted':floor},
        selected=chosen,keys={},pages=[],report=dict(
            unique_updated_ids=len(ids),matched_wear_ids=len(first),
            missing_for_earlier_cut=10-len(first),repeated_full_rows=sum(
                floor<=r[0]<scan_end and r[0]>origin and r[5] is not None for r in common)-len(first),
            discarded_events=dict(sorted(discarded.items())),post_only_updates=sum(
                floor<=r[0]<scan_end and r[0]>origin for r in post-pre),
            precheck_updates_no_longer_identical=len(pre-post),
            prior_receipts_preserved=prior_ok,
            ten_update_advance_ms=scan_end-cut,conditional_advance_ms=scan_end-floor,
            from_earliest_selected_ms=last-min(r[0] for r in chosen) if chosen else None,
            from_tenth_receipt_ms=last-cut if chosen else None,
            conditional_span_ms=last-floor,uninterrupted_presence_verified=False))


def track(prev,cur,index,books,key,updates,enabled,offsets,bracket):
    """Account and order matching are provided by the existing order audit.
    Each of the three timing rules follows the SAME B2 top-five orders.
    """
    state=cur.get('_retained')
    if state is None:return
    before=prev['pages'][index]['stamp'][1]
    stamp=cur['pages'][index]['stamp']
    out=dict(goods=cur['pages'][index]['goods'],measured=enabled)
    for mode,cut in state['cuts'].items():
        hits={oid for oid,(old,new) in updates.items()
              if bracket(old,new,before,cut,stamp,offsets)=='inside'} if enabled else set()
        out[mode]={}
        for label,book in zip(('direct','mapped'),books,strict=True):
            selected={key(r,m) for r,m in book[:5]}
            if '_retained' in prev:
                prior=prev['_retained']['keys'].get((index,mode,label),{})
            else:
                prior=prev.get('_update_seats',{}).get((index,label),{})
            common={k:seat for k,seat in prior.items() if k in selected and k[0] in hits}
            state['keys'][index,mode,label]=common
            out[mode][label]=dict(same_b2=len(common),
                same_b2_after_leader_234=sum(seat>=2 for seat in common.values()))
            if mode=='if_uninterrupted':
                # Integer local time. u > cut+H iff cut <= u-H-1.
                # This is a necessary timing bound, never a request to delay.
                need=[max(0,cur['material_end']+offsets[1]+1-updates[k[0]][1][0])
                      for k in common]
                out[mode][label]['required_advance_for_five_ms']=max(need) if len(need)==5 else None
    for label in ('direct','mapped'):
        chain=[state['keys'][index,mode,label] for mode in state['cuts']]
        check(chain[0].keys()<=chain[1].keys()<=chain[2].keys())
        check(chain[0]==cur['_update_seats'][index,label])
    state['pages'].append(out)


def summarize(rounds,cuts):
    """Return no C+D result after a failed D, invalidated receipts or absent evidence."""
    states=[rnd['_retained'] for rnd in rounds[2:] if '_retained' in rnd]
    out=dict(stages=[],same_orders_C_D=None,independent_samples_added=0,real_ev_usd=None,
             used_for_selection=False,used_in_pricing=False,execution_verified=False)
    if not cuts:return out
    complete=all(c['all_pages_bound'] and c['original_8_or_9'] for c in cuts)
    for label,s in zip(('C','D'),states):
        pages=s['pages']
        complete=complete and s['report']['prior_receipts_preserved'] and len(pages)==4 and all(
            p['measured'] for p in pages)
        out['stages'].append(dict(through=label,**s['report'],pages=pages))
    if len(states)!=2 or len(cuts)!=3 or not complete:return out
    result={}
    for label in ('direct','mapped'):
        data={}
        for mode in states[-1]['cuts']:
            rows=[p[mode][label] for p in states[-1]['pages']]
            counts=[r['same_b2'] for r in rows]
            data[mode]=dict(by_product=counts,total=sum(counts),
                 after_leader_234=sum(r['same_b2_after_leader_234'] for r in rows))
        data['b2_slots']=cuts[0]['order_changes'][label+'_top5_slots']
        # Give no target if even the widest admissible cut misses one seat.
        data['minimum_advance_for_20_ms']=[max(
            p['if_uninterrupted'][label]['required_advance_for_five_ms'] for p in s['pages'])
            for s in states] if data['if_uninterrupted']['total']==20 else None
        data['extra_with_ten_updates']=data['ten_updates']['total']-data['snapshot']['total']
        data['unsupported_if_only_silence']=data['if_uninterrupted']['total']-data['ten_updates']['total']
        result[label]=data
    out['same_orders_C_D']=result
    return out
