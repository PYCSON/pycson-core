"""One clock horizon for a complete four-page sweep. UI-only terms never
promote a null expiry to a verified buyer. No extra requests or raw dates.
"""
from collections import Counter
import exitproof
from verify import alias,check

HORIZON=30000

def required(response,stop,high):
    # Keep both the existing local guard and the worst possible server clock.
    check(stop>=response)
    return HORIZON+(stop-response)+max(0,high)

def apply(rnd,by_order):
    clock=rnd['audit']['order_clock']
    paired=rnd.get('supply_mode') and clock['status']=='bounded'
    high=clock['offset_ms'][1]
    out=[]; candidates=[]
    for p in rnd['pages']:
        b=p['stamp'][1]
        need=required(b,rnd['stop'],high)
        counts=Counter();ids={}
        for r,m in by_order(p):
            seen='dd' in m
            value=m.pop('dd',None)
            if seen:
                check('tm' in m and r['oid'] and dict(p.get('screen',{}).get('actions',[])).get(r['oid']))
                check(value is None or value=='conflict' or (type(value)is list and len(value)==2 and
                      type(value[0])is int and 0<=value[0]<=66001 and alias(value[1])))
                if type(value)is list:
                    dt,tag=value
                    check(dt in (0,66001) or (b+dt)%1000==0)
                    api=m['tm'][1]
                    if api is not None:check(min(60001,dt)==api)
                elif value=='conflict':check(m['tm'][1] is not None)
            if not paired or not m.get('supply_match'):continue
            if m.get('shown')==1:counts['one_remaining']+=1
            if seen:counts['labelled']+=1
            if value=='conflict':
                counts['conflicting_dates']+=1
                m['clock_block']=True
                continue
            if r['time_ok'] and not m.get('clock_block'):
                left=m['tm'][1]
                check(type(left)is int)
                counts['page_pass']+=1
                if left<=need:
                    counts['clipped_unknown' if left==60001 else 'insufficient_at_stop']+=1
                    m['clock_block']=True
                else:counts['joint_pass']+=1
            if r['expiry']!=['null','unknown','unknown']:continue
            counts['null']+=1
            if m.get('shown')==1:counts['null_one_remaining']+=1
            if type(value)is not list:continue
            if dt<=need:
                counts['display_too_short']+=1
                m['clock_block']=True
                continue
            if not m.get('clock_block') and m.get('display_supported') and m.get('shown')==1:
                # Only single remaining units. Also require whole-order terms,
                # account mapping and locked wear in summarize().
                ids[r['oid']]=tag
                counts['one_visible_candidate']+=1
        candidates.append(ids)
        out.append(dict(wait_ms=rnd['stop']-b,minimum_exclusive_ms=need,counts=dict(sorted(counts.items()))))
    if paired:
        rnd['_display_end']=candidates
        rnd['audit']['joint_deadline']=dict(pages=out,guard_ms=HORIZON,display_promoted=False)

def summarize(rounds,locked):
    z=dict(display_sensitivity_only=True,changed_selection_from_positive_label=False,
           confirmed_buyers=0,added_samples=0,real_ev=None,cuts=[])
    if len(locked)!=10 or not 2<=len(rounds)<=4 or '_display_end' not in rounds[0]:return z
    g=sum(x.family==0 for x in locked)
    cost=sum(x.cost for x in locked)
    frames=[]
    for i,rnd in enumerate(rounds[1:],1):
        offers=rnd.get('_exit_offers')
        if not offers or len(offers)!=4 or '_display_end' not in rnd:break
        frame=[];hits=[]
        for j,book in enumerate(offers):
            rows=[];n=0
            for bid in book:
                who,grp,price,key=bid
                if who[3]!='linked':continue
                if key is None:
                    rows.append(bid)
                    continue
                oid=key[0]
                label=rnd['_display_end'][j].get(oid)
                if not label:continue
                # B requires a consistent date on BOTH passes. A changed date
                # on this exact order is never stitched to an older observation.
                if i==1 and rounds[0]['_display_end'][j].get(oid)!=label:continue
                if any(q['_display_end'][j].get(oid,label)!=label for q in rounds[:i]):continue
                rows.append(bid);n+=1
            frame.append(rows);hits.append(n)
        frames.append(frame)
        grouped=exitproof.organize(frames,True)
        if grouped is None:break
        base=exitproof.snapshot(grouped,i,False)[0][-1]
        extended=exitproof.snapshot(grouped,i,True)[0][-1]
        z['cuts'].append(dict(through=('B2','C','D')[i-1],visible_only_rows=hits,
             api_depth=list(map(len,base)),conditional_depth=list(map(len,extended)),
             additional_seats=sum(min(5,len(a))-min(5,len(b)) for a,b in zip(extended,base)),
             api_pressure=exitproof.marks(base,g,cost),
             conditional_pressure=exitproof.marks(extended,g,cost)))
    return z
