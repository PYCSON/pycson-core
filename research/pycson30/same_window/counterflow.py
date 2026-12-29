"""Read-only counter trajectories on immutable B2 orders. No bid admission.

N,R,F,Q := num,real_num,frozen_num,positive displayed residual.
Conditional model only: a reservation moves Q->F, release F->Q,
and processing F->R. Snapshots cannot tell which unit moved or why.
"""
from collections import Counter, defaultdict
import countproof, orderchange

LABELS=('direct','mapped','null_only')


def transition(a,b):
    """Classify observable NET changes only. No inference about event identity."""
    for row in (a,b):
        if len(row)!=4 or any(type(v) is not int or v<0 for v in row):
            return 'invalid'
        n,r,f,q=row
        if q<=0 or n!=r+f+q:return 'invalid'
    if a[0]!=b[0]:return 'different_total'
    dr,df,dq=(v-u for u,v in zip(a[1:],b[1:]))
    if dr<0:return 'R_decreased'
    if dr==0:
        return 'unchanged' if not df else ('F_down_Q_up' if df<0 else 'F_up_Q_down')
    if df<0:
        if dq==0:return 'F_down_R_up_Q_flat'
        return 'F_down_R_up_Q_up' if dq>0 else 'F_down_R_up_Q_down'
    return 'F_up_R_up' if df else 'R_up_Q_down'


def order_key(t):
    r,m=t
    return r['oid'],r['user'],m['profile'],m.get('shop'),r['link']


def pin(rnd,index,direct,mapped,null_rows,gid):
    # Keep the exact B2 book including tie ordering. Never drop a short order
    # then promote a larger one. The null lane has no price ranks or proceeds.
    seen={gid(t) for t in mapped}
    candidates=defaultdict(list)
    for t in null_rows:
        if gid(t) not in seen:candidates[gid(t)].append(t)
    distinct=[v[0] for v in candidates.values() if len(v)==1]
    rnd.setdefault('_counter_pins',{})[index]=dict(direct=direct[:5],mapped=mapped[:5],
                                                        null_only=distinct)


def match(prior,current,bad,label):
    # A partial freeze may be inspected but NEVER enters a price book.
    if current is None:return False
    a,m=prior
    b,z=current
    if (order_key(prior)!=order_key(current) or countproof.stable(prior,current,bad)
        or not z.get('supply_match') or not z.get('display_supported')
        or b['order_type']!=a['order_type'] or a['num']!=b['num']
        or not z['pay'] or not z['cool'] or z['fee']!='nominal'
        or not z['shown'] or not z.get('shop')):return False
    if label=='null_only':
        if b['expiry']!=['null','unknown','unknown']:return False
    elif not b['time_ok']:return False
    return transition(countproof.row_value(*prior),countproof.row_value(*current))!='invalid'


def observe(rounds,index,bad,gid,paired):
    """Read one immutable prefix. Only aggregate labels are persisted."""
    prev,cur=rounds[-2:]
    before,after=prev['pages'][index],cur['pages'][index]
    anchors=rounds[1]['_counter_pins'][index]
    lookup={r['oid']:(r,m) for r,m in paired.by_order(after) if r['oid']}
    state=cur.get('_retained')
    shifts=paired.offset([s for rnd in rounds for s in rnd['stamps']])
    for label,items in anchors.items():
        # If groups later merge, discard both ambiguous trajectories.
        owners=Counter(gid(t) for t in items)
        result={}
        for rank,item in enumerate(items):
            key=order_key(item)
            previous=prev.get('_counter_tracks',{}).get((index,label),{}).get(rank)
            prior=item if len(rounds)==2 else previous['last'] if previous else None
            now=lookup.get(key[0])
            if prior is None or owners[gid(item)]!=1 or not match(prior,now,bad,label):continue
            step=dict(last=now)
            if state:
                x=countproof.row_value(*prior)
                y=countproof.row_value(*now)
                kind=transition(x,y)
                step.update(kind=kind,up=y[1]>x[1],partial=bool(y[2]),timing={})
                for channel in ('snapshot','ten_updates'):
                    timed=False
                    if prev.get('changes') is not None and cur.get('changes') is not None:
                        timed=orderchange.bracket(prev['changes'][index].get(key[0]),
                            cur['changes'][index].get(key[0]),before['stamp'][1],
                            state['cuts'][channel],after['stamp'],shifts)=='inside'
                    step['timing'][channel]=timed
            result[rank]=step
        cur.setdefault('_counter_tracks',{})[index,label]=result


def summarize(rounds,cuts,retained):
    """Return a B2 capacity bound even if C/D subsequently fails. No backfill."""
    base=rounds[1]
    out=dict(used_in_pricing=False,used_for_selection=False,expiry_inferred=False,
        execution_verified=False,confirmed_buyers=0,independent_samples_added=0,
        b2=None,stages=[],same_orders_C_D=None)
    if not cuts or not cuts[0]['all_pages_bound'] or not cuts[0]['original_8_or_9']:return out
    pins=base['_counter_pins']
    out['b2']={}
    for label in LABELS:
        values=[[m['shown'] for r,m in pins[i][label]] for i in range(4)]
        # These are bounds for two specific signals, not bounds on true demand.
        out['b2'][label]=dict(
            original_by_product=[len(v) for v in values],
            Q_one=sum(x==1 for v in values for x in v),
            Q_two=sum(x==2 for v in values for x in v),
            possible_two_moves_allowing_R_reversal_by_product=[
                sum(r['num'][1]>=2 for r,m in pins[i][label]) for i in range(4)],
            possible_two_R_rises_by_product=[sum(x>=3 for x in v) for v in values],
            possible_two_R_rises_after_leader_234=(
                sum(x>=3 for v in values for x in v[2:5]) if label!='null_only' else None))
    for rnd,cut in zip(rounds[2:],cuts[1:],strict=True):
        if (not cut['all_pages_bound'] or not cut['original_8_or_9'] or
            cut['order_changes']['measured_pages']!=4 or
            not rnd['_retained']['report']['prior_receipts_preserved']):break
        stage=dict(through=cut['through'])
        for label in LABELS:
            steps=[s for i in range(4) for s in rnd['_counter_tracks'][i,label].values()]
            def hist(items):return dict(sorted(Counter(s['kind'] for s in items).items()))
            n=sum(out['b2'][label]['original_by_product'])
            stage[label]=dict(lost_or_excluded=n-len(steps),net_changes=hist(steps),
                partial_freeze_excluded_from_depth=sum(s['partial'] for s in steps),
                timed_changes={k:hist(s for s in steps if s['kind']!='unchanged' and s['timing'][k])
                               for k in ('snapshot','ten_updates')})
        out['stages'].append(stage)
    if len(out['stages'])!=2 or retained['same_orders_C_D'] is None:return out
    result=out['same_orders_C_D']={}
    for label in LABELS:
        result[label]={}
        for channel in ('snapshot','ten_updates'):
            rises=[0]*4
            eligible=[0]*4
            fallback=flat=reverse=unfreeze=0
            for i in range(4):
                c,d=(r['_counter_tracks'][i,label] for r in rounds[2:])
                kept=rounds[-1]['_retained']['keys'].get((i,channel,label),{})
                for rank,step in d.items():
                    before=c[rank]
                    if not (before['timing'][channel] and step['timing'][channel]):continue
                    if before['kind']=='F_up_Q_down':
                        flat+=int(step['kind']=='F_down_R_up_Q_flat')
                        unfreeze+=int(step['kind']=='F_down_Q_up')
                    in_book=order_key(step['last']) in kept
                    if in_book and (step['kind']=='R_decreased' or before['kind']=='R_decreased'):
                        reverse+=1
                    if before['up'] and step['up']:
                        rises[i]+=1
                        if in_book:
                            eligible[i]+=1
                            fallback+=int(rank>=2)
            summary=dict(timed_R_rises_by_product=rises,
                F_up_then_F_down_R_up_Q_flat=flat,F_up_then_F_down_Q_up=unfreeze)
            if label!='null_only':
                # Exact intersection with the previous timing tool. Any
                # changed terms, interrupted mapping or substitutions stay out.
                summary.update(original_timed_moves=retained['same_orders_C_D'][label][channel]['total'],
                    moves_with_R_decrease=reverse,original_two_R_rises_by_product=eligible,
                    after_leader_234_two_R_rises=fallback)
            result[label][channel]=summary
    return out
