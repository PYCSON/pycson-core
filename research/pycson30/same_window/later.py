"""Retrospective, adjacent reads only. No expiry or execution inference.
A change in the count and a later timestamp are two facts, not a timed sale.
"""
from collections import Counter
from fractions import Fraction as F
import countproof, exitproof, orderchange, verify

NAMES=('B2','C','D')
GAP=30000

def stamp_test(old,new,old_stamp,stop,stamp,offset):
    # Only local dates/requests through the immediately following observation.
    return orderchange.bracket(old,new,old_stamp[1],stop+GAP,stamp,offset)

def rows(frame,j):
    p=frame['pages'][j]
    table={}
    for r,m in zip(p['diagnostic']['rows'],p['paired'],strict=True):
        oid=r['oid']
        if oid: table[oid]=(r,m) if oid not in table else None
    return table

def classify(prev,cur,j,old,new,offset):
    if not old or not new or countproof.stable(old,new,set()):return 'unmatched'
    a,m=old
    b,n=new
    if a['num']!=b['num'] or a['order_type']!=b['order_type']:return 'different_total_or_type'
    if not all(x.get('display_supported') and x.get('supply_match') and
       r['frozen'][1]==0 and r['num'][1]-r['real'][1]==x['shown']>0 for r,x in (old,new)):
        return 'unsupported_quantity'
    k=a['oid']
    t=stamp_test(prev['changes'][j].get(k),cur['changes'][j].get(k),prev['stamps'][j],
                 prev['stop'],cur['stamps'][j],offset)
    if t!='inside':return t
    if b['real'][1]<a['real'][1]:return 'counter_reversal'
    if b['real'][1]==a['real'][1]:return 'stamp_only'
    return 'stamp_and_count'

def later_cut(rounds,index,paired):
    prev,cur=rounds[index:index+2]
    offset=paired.offset([s for rd in rounds[:index+2] for s in rd['stamps']])
    if offset[0]>offset[1] or any(r.get('changes') is None for r in [prev,cur]):return None
    keep=[];details=[];wide=[]
    for j,book in enumerate(prev['_exit_offers']):
        before,after=rows(prev,j),rows(cur,j)
        # The two passes must separately pass original wear/fee/quantity and identity
        # controls. The order key includes price, terms, ID type and order ID.
        lookup={(w,k) for w,_,_,k in cur['_exit_offers'][j] if k is not None}
        cover=[];stamp_only=[];counts=Counter()
        for offer in book:
            who,group,fen,key=offer
            if who[3]!='linked':continue
            if key is None:
                counts['explicit']+=1
                cover.append(offer)
                continue
            if (who,key) not in lookup:
                counts['not_matched_or_ineligible']+=1
                continue
            oid=key[0]
            outcome=classify(prev,cur,j,before.get(oid),after.get(oid),offset)
            counts[outcome]+=1
            if outcome=='stamp_and_count':cover.append(offer)
            if outcome=='stamp_only':stamp_only.append(offer)
        wide.append(cover+stamp_only)
        keep.append(cover)
        details.append(dict(sorted(counts.items())))
    return keep,details,wide

def summarize(rounds,locked,paired):
    z=dict(retrospective=True,expiry_inferred=False,continuous_availability_verified=False,
           verified_buyers=0,real_ev_usd=None,execution_verified=False,used_for_selection=False,
           added_samples=0,horizon_ms=GAP,comparisons=[],terminal=None)
    if len(locked)!=10 or not 2<=len(rounds)<=4:return z
    frames=[]
    for q in rounds[1:]:
        f=q.get('_exit_offers')
        if not f or len(f)!=4:break
        frames.append(f)
    if not frames:return z
    # Terminal null orders have no follow-up. Report them as censored.
    z['terminal']=dict(through=NAMES[len(frames)-1],
          null_rows_without_followup=[sum(w[3]=='linked' and k is not None for w,_,_,k in b)
                                      for b in frames[-1]])
    g=sum(t.family==0 for t in locked); cost=sum(t.cost for t in locked)
    weights=[F(g,20)]*2+[F(10-g,20)]*2
    spend=(F(cost,1000)*F('1.039')+F('.35'))*verify.CARRY
    selected=[];relaxed=[]
    for i in range(1,len(frames)):
        got=later_cut(rounds,i,paired)
        if got is None:break
        eligible,details,wide=got
        relaxed.append(wide)
        selected.append(eligible)
        # Do not revive a group missing at the previous cut. No D quote is
        # used to value C and no C price used to value B.
        filtered=exitproof.organize(selected,True)
        allrows=exitproof.organize(frames[:i],True)
        permissive=exitproof.organize(relaxed,True)
        if any(t is None for t in (filtered,allrows,permissive)):break
        # Alternative sensitivity only. Unchanged counts must not masquerade
        # as decreases, particularly when just one unit was on the page.
        wider,offers=exitproof.snapshot(permissive,i,True)
        relaxed_book=wider[-1]
        full=exitproof.snapshot(allrows,i,True)[0][-1]
        explicit=exitproof.snapshot(allrows,i,False)[0][-1]
        ladders,raw=exitproof.snapshot(filtered,i,True)
        book=ladders[-1]
        z['comparisons'].append(dict(at=NAMES[i-1],checked_by=NAMES[i],
            also_allow_stamp_only=dict(depth=list(map(len,relaxed_book)),
                seats=sum(min(5,len(b)) for b in relaxed_book),
                conditional=exitproof.marks(relaxed_book,g,cost),
                ceiling=exitproof.upper(relaxed_book,offers[-1],weights,spend)),
            page_row_counts=details,explicit_depth=list(map(len,explicit)),
            all_null_depth=list(map(len,full)),filtered_depth=list(map(len,book)),
            seats=sum(min(5,len(b)) for b in book),
            conditional_on_later_evidence=exitproof.marks(book,g,cost),
            ceiling_within_filtered_rows=exitproof.upper(book,raw[-1],weights,spend)))
    return z

def present(data):
    if not data or not data['comparisons']:return ''
    vals='、'.join(x['at']+' '+str(x['seats'])+'/20' for x in data['comparisons'])
    return '事后对照（明确期限，或上轮结束 30 秒后有更新且复查见余量减少）为 '+vals+'。末轮空期限缺少后续复查，不能证明持续有效。'
