"""Endpoint evidence for unchanged single-unit null-expiry orders.
No order is authorized, no interpolated survival, no sample or selection change.
"""
from collections import Counter
import countproof, exitproof, later, orderchange

def gap(prev,cur,bounds):
    """Minimum response generation gap over a common integer server offset.
    For offset x, earliest current = max(a, d-x); latest prior = min(b,e+999-x).
    The maximum of the four differences has this exact minimum (the two
    constant terms dominate the crossing of the rising and falling lines).
    """
    lo,hi=bounds
    if lo>hi:return None
    _,b,e=prev
    a,_,d=cur
    return max(a-b,d-e-999,a+lo-e-999,d-hi-b)

def unit(item):
    if not item:return False
    r,m=item
    return (m.get('supply_match') and m.get('display_supported')
            and countproof.row_value(r,m)==(1,0,0,1)
            and r['expiry']==['null','unknown','unknown'] and r['link']=='linked'
            and not m.get('clock_block') and not m.get('supply_block'))

def anchor(first,second,cut,prior,stamp,bounds):
    # B1 and B2 are a single decision. A time shared by B1 and B2 may
    # anchor B once, but it cannot serve as a later independent update.
    if not first or not second or first[0] is None or second[0] is None:return False
    lo,hi=bounds
    if lo>hi or first[0]>min(prior[1]+hi,prior[2]+999):return False
    if second!=first and second[0]<=first[1]:return False
    return second[0]>cut+hi and second[1]<=max(stamp[2],stamp[0]+lo)

def isolated(times,oid):
    # Resolving two rows to the same second need not mean a bulk refresh.
    # Only a separate worst-case control removes ambiguous coincidences.
    a,b=times[oid]
    return not any(key!=oid and tick and tick[0] is not None and
                   tick[0]<=b and tick[1]>=a for key,tick in times.items())

def price(frames,g,cost):
    grouped=exitproof.organize(frames,True)
    if grouped is None:return None
    book=exitproof.snapshot(grouped,len(frames),True)[0][-1]
    return dict(depth=list(map(len,book)),seats=sum(min(len(b),5) for b in book),
                conditional=exitproof.marks(book,g,cost))

def measure(rounds,locked,paired):
    report=dict(cuts=[],real_ev_usd=None,confirmed_buyers=0,added_samples=0,
        expiry_inferred=False,continuous_presence_proven=False,execution_verified=False,
        used_for_selection=False,scope='explicit_plus_null_unit_only')
    if len(locked)!=10 or not 2<=len(rounds)<=4:return report
    ready=max(rounds[0]['material_end'],*(max(x.since,x.quote_since) for x in locked))
    g=sum(x.family==0 for x in locked)
    cost=sum(x.cost for x in locked)
    seen=[set() for _ in range(4)]
    timed=[{} for _ in range(4)]
    separate=[set() for _ in range(4)]
    repeats=[];fresh=[];distinct=[]
    for i,cur in enumerate(rounds[1:],1):
        prev=rounds[i-1]
        offers=cur.get('_exit_offers')
        if not offers or len(offers)!=4 or any(x.get('changes') is None for x in (prev,cur)):break
        bounds=paired.offset([s for r in rounds[:i+1] for s in r['stamps']])
        if bounds[0]>bounds[1]:break
        cutoff=ready if i==1 else max(prev['stop'],cur['material_end'])
        repeat=[];active=[];stats=[];across=[];single=[]
        for j,book in enumerate(offers):
            before,after=later.rows(prev,j),later.rows(cur,j)
            a,b=prev['stamps'][j],cur['stamps'][j]
            prior=seen[j];prior_active=timed[j]
            seen[j]=set();timed[j]={}
            prior_sep=separate[j];separate[j]=set()
            left=[];right=[];ind=[];counts=Counter();gaps=[]
            for bid in book:
                who,group,fen,key=bid
                if who[3]!='linked':continue
                if key is None:
                    # Same explicit rows in both controls. No update claim.
                    left.append(bid);right.append(bid);ind.append(bid)
                    counts['explicit']+=1
                    continue
                oid=key[0];identity=(who,key)
                old,new=before.get(oid),after.get(oid)
                if not unit(new):continue
                counts['null_unit_now']+=1
                if (i>1 and identity not in prior) or not unit(old) or (
                    countproof.stable(old,new,set()) or old[0]['order_type']!=key[1]):
                    counts['not_original']+=1
                    continue
                seen[j].add(identity);left.append(bid)
                counts['same_unit']+=1
                t0,t1=prev['changes'][j].get(oid),cur['changes'][j].get(oid)
                if i==1:
                    if not anchor(t0,t1,cutoff,a,b,bounds):
                        counts['unanchored_B']+=1
                        continue
                else:
                    if identity not in prior_active:
                        counts['earlier_signal_missing']+=1
                        continue
                    result=orderchange.bracket(t0,t1,a[1],cutoff,b,bounds)
                    if result!='inside':
                        counts[result]+=1
                        continue
                    gaps.append(t1[0]-t0[1])
                    across.append(t1[0]-prior_active[identity])
                timed[j][identity]=t1[1] if i==1 else prior_active[identity]
                right.append(bid);counts['unit_signal']+=1
                if not isolated(cur['changes'][j],oid):
                    counts['overlap_other_row']+=1
                elif i==1 or identity in prior_sep:
                    ind.append(bid);separate[j].add(identity)
            repeat.append(left);active.append(right);single.append(ind)
            stats.append(dict(counts=dict(sorted(counts.items())),
                response_gap_min_ms=gap(a,b,bounds) if counts['same_unit'] else None,
                own_update_gap_min_ms=min(gaps,default=None)))
        repeats.append(repeat);fresh.append(active);distinct.append(single)
        reference=price(repeats,g,cost);signal=price(fresh,g,cost)
        if reference is None or signal is None:break
        report['cuts'].append(dict(through=('B2','C','D')[i-1],pages=stats,
            repeat_only=reference,in_window_update=signal,
            excluding_coincident_ticks=price(distinct,g,cost),
            min_B2_to_current_update_ms=min(across,default=None),
            units_with_signal_by_page=[len(x) for x in timed],
            unit_groups_by_page=[len({who[2] for who,key in v}) for v in timed]))
    return report

def present(summary):
    if not summary or len(summary['cuts'])<2:return ''
    end=summary['cuts'][-1]
    counts='、'.join(str(n) for n in end['unit_groups_by_page'])
    return '至 '+end['through']+'，四品同价原单每轮有本单时间证据的空期限单件组数为 '+counts+'。只核对观测端点。'
