"""Evidence of an order event during material visibility, not a TTL estimate.

Never fetch data, change initial selection, or re-use a past price. Compare
the same locked ten at three cuts. All per-order facts are session-local.
"""
from collections import Counter
import exitproof


def capture(pages):
    """Keep relative creation evidence in memory only, before tm/ut stripping.
    The decoder validates tm and ut before any of these records can be used.
    """
    result=[]
    for p in pages:
        rows={}
        for r,m in zip(p['diagnostic']['rows'],p['paired'],strict=True):
            key=r['oid']
            if not key:
                continue
            unit=r['created'][1]
            tm,update=m.get('tm'),m.get('ut')
            dt=tm[0] if type(tm) is list and len(tm)==2 and type(tm[0]) is int else None
            ut=update[0] if type(update) is list and len(update)==2 else 'missing'
            if dt is None or dt<=-45001 or dt>=1001 or unit not in ('s','ms'):
                span=None
            else:
                start=p['stamp'][2]+dt
                span=(start,start+(999 if unit=='s' else 0))
            rows[key]=(span,ut,r['order_type'],m['tag']) if key not in rows else None
        result.append(rows)
    return result


def offset(sweep):
    stamps=sweep['stamps']
    return max(d-b for a,b,d in stamps),min(d+999-a for a,b,d in stamps)


def limits(cut,stamp,bounds):
    # All times in local or server integer ms. Server Date is truncated to s.
    lo,hi=bounds
    if lo>hi:
        return None
    a,b,d=stamp
    return cut+hi+1,max(d,a+lo)


def opportunities(interval):
    if interval is None:
        return None
    l,h=interval
    return dict(ms=max(0,h-l+1),whole_seconds=max(0,(h-999)//1000-((l+999)//1000)+1))


def grade(info,interval):
    if info is None or interval is None or info[0] is None:
        return 'ambiguous_or_clipped'
    if info[1] in ('before_creation','after_date'):
        return 'clock_contradiction'
    l,h=interval
    a,b=info[0]
    if a<l:
        return 'earlier_or_straddles'
    if b>h:
        return 'not_before_response'
    return 'born'


def joint(cut,left,right,j):
    a=limits(cut,left['stamps'][j],offset(left))
    b=limits(cut,right['stamps'][j],offset(right))
    if a is not None and b is not None:
        return max(a[0],b[0]),min(a[1],b[1])


def classify(token,current,first,interval,prior_ids,moving,prior_tokens,who):
    oid,kind,tag,fen=token
    item=current.get(oid)
    if not item or item[2:]!=(kind,tag):
        return 'missing_or_mismatch'
    if first is not None:
        other=first.get(oid)
        if not other or other[0]!=item[0] or other[2:]!=item[2:]:
            return 'changed_in_B'
        if other[1] in ('before_creation','after_date'):
            return 'clock_contradiction'
    elif oid in prior_ids:
        # Quantity changes only on the very same earlier order, never a
        # page-level update, reappearing ID or replacement by a different bid.
        if (who,token) in prior_tokens and oid in moving:
            return 'quantity_change'
        return 'seen_before'
    return grade(item,interval)


def track(rounds,locked):
    # B cutoff is when the last original listing AND its locked quote were
    # available. Selecting a cheaper lot after seeing the bids is forbidden.
    base=rounds[0]['material_end']
    ready=max(base,*(max(r.since,r.quote_since) for r in locked))
    status=dict(verified_expiries=0,verified_buyers=0,confirmed_furnaces=0,
        used_for_selection=False,added_samples=0,real_ev_usd=None,execution_verified=False,
        priced_as_live=False,b_last_quote_lag_ms=ready-base)
    if not 2<=len(rounds)<=4 or len(locked)!=10 or ready>rounds[0]['stop']:
        return dict(status,measured=False)
    if any(not q.get('_exit_offers') for q in rounds[1:]) or any(
            not q.get('_birth') for q in rounds):
        return dict(status,measured=False)
    cost=sum(t.cost for t in locked)
    g=sum(t.family==0 for t in locked)
    history=set()
    carry=[set() for _ in range(4)]
    lanes={k:[] for k in ('snapshot_birth','ten_birth','ten_event')}
    cuts=[]
    for step,cur in enumerate(rounds[1:]):
        initial=step==0
        if initial:
            start=ready
        else:
            start=max(cur['material_end'],rounds[step]['stop'])
        frames={k:[] for k in lanes}
        pages=[]
        for j,offers in enumerate(cur['_exit_offers']):
            pair=rounds[0]['_birth'][j] if initial else None
            if initial:
                test=joint(start,rounds[0],cur,j)
                early=joint(base,rounds[0],cur,j)
            else:
                early=test=limits(start,cur['stamps'][j],offset(cur))
            counts=Counter()
            moving=cur.get('_timed_moves',{}).get(j,set()) if not initial else set()
            records=cur['_birth'][j]
            prior=carry[j]
            carry[j]=set()
            for a in frames.values():
                a.append([])
            for offer in offers:
                who,group,fen,token=offer
                if who[3]!='linked':
                    continue
                if token is None:
                    for a in frames.values():
                        a[j].append(offer)
                    counts['explicit']+=1
                    continue
                args=(history,moving,prior,who)
                actual=classify(token,records,pair,test,*args)
                counts[actual]+=1
                before=classify(token,records,pair,early,*args) if initial else actual
                if before=='born':
                    frames['snapshot_birth'][j].append(offer)
                    if actual!='born':
                        counts['lost_to_late_quote']+=1
                if actual=='born':
                    frames['ten_birth'][j].append(offer)
                if actual in ('born','quantity_change'):
                    frames['ten_event'][j].append(offer)
                    carry[j].add((who,token))
            pages.append(dict(window=opportunities(test),snapshot=opportunities(early),
                              eligible_rows=dict(sorted(counts.items()))))
        for read in ([rounds[0],cur] if initial else [cur]):
            for m in read['_birth']:
                history.update(m)
        for k in lanes:
            lanes[k].append(frames[k])
        cuts.append(dict(through=exitproof.LABELS[step],pages=pages))
    def score(inputs):
        # Re-use original group equivalence and gross-price ordering, add no
        # account at C/D that was absent earlier. Never fill a gap retroactively.
        data=exitproof.organize(inputs,True)
        if data is None:
            return None
        books,_=exitproof.snapshot(data,len(inputs),True)
        return [dict(depth=list(map(len,b)),seats=sum(min(len(x),5) for x in b),
                     conditional=exitproof.marks(b,g,cost)) for b in books]
    for k,inputs in lanes.items():
        rows=score(inputs)
        if rows is None:
            return dict(status,measured=False)
        for c,r in zip(cuts,rows,strict=True):
            c[k]=r
    return dict(status,measured=True,cuts=cuts)


def summarize(rounds,locked,chain):
    result=track(rounds,locked)
    done=bool(result['measured'] and len(rounds)==4 and chain['stop_reason']=='D_observed')
    result.update(complete=done,conditional_stress_all=None)
    if done:
        pts=[q['ten_event']['conditional'] for q in result['cuts']]
        if all(pts):
            result['conditional_stress_all']=all(t['pressure_line_stress'] for t in pts)
    return result


def present(x):
    if not x or not x.get('measured'):
        return ''
    b=x['cuts'][0]
    lost=b['snapshot_birth']['seats']-b['ten_birth']['seats']
    text='从十件报价到齐时起核对建单时间，B 比快照起算少 '+str(lost)+' 席。'
    if x['complete']:
        text+='明确期限或同窗逐单活动的条件席位 B、C、D 各为 '+str(
            [r['ten_event']['seats'] for r in x['cuts']])+'，每轮最多 20。'
    return text+'活动不证明剩余有效期。'
