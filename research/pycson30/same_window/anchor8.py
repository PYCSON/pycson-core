"""Read-only, unpriced buyer evidence while only the eight originals are supported."""
from fractions import Fraction as F
from itertools import combinations_with_replacement
import focusbook, focusfloor, focusflow, focuspair, focuswear, join
from verify import EDGES, check


def choose(chosen, bands):
    """Freeze the widest common first-book interval for two theoretical slots."""
    check(len(chosen)==len({r.bucket for r in chosen})==8 and all(r.base for r in chosen))
    total=sum(r.wear for r in chosen)
    gallery=sum(r.family==0 for r in chosen)
    spans=[]
    for name in focusbook.INPUTS:
        family,l,h,j=join.SPECS[name]
        spans.append((int(family==0),(max(l,EDGES[j])-l)/(h-l),(min(h,EDGES[j+1])-l)/(h-l)))
    # The stored first book may be subdivided at previous-book cut points.
    # Coalesce adjacent support before choosing so old splits have no vote.
    ranges=[]
    for d in bands:
        lo,hi=F(d['lo']),F(d['hi'])
        check(focuswear.BASE[0]<=lo<hi<=focuswear.BASE[1] and min(d['depth'])>=5)
        check(not ranges or ranges[-1][1]<=lo)
        if ranges and ranges[-1][1]==lo:ranges[-1]=(ranges[-1][0],hi)
        else:ranges.append((lo,hi))
    best=None
    for a,b in combinations_with_replacement(spans,2):
        if not 1<=gallery+a[0]+b[0]<=9:continue
        for left,right in ranges:
            lo=max(left,(total+a[1]+b[1])/10)
            hi=min(right,(total+a[2]+b[2])/10)
            if lo>=hi:continue
            rank=(-(hi-lo),lo)
            if best is None or rank<best[0]:best=rank,lo,hi
    return None if best is None else best[1:]


def attach(report,route,chosen):
    pair=report['pair4']
    # An actual candidate, lost supplement, or a failed close cannot fall back
    # to a different, hypothetical ten. Keep the existing solver result intact.
    if (report.get('retained')!=8 or report['wear_screen']['status']!='outer_only'
        or report.get('b_depth',{}).get('status')!='no_material_pair'
        or pair.get('status')!='outer_only'
        or pair.get('midpoint',{}).get('status')!='visible'
        or pair.get('closing',{}).get('bracketed_items')!=8):
        return
    first=route['wear4']
    pick=choose(chosen,first['bands'])
    if pick is None:return
    lo,hi=pick
    x=(lo+hi)/2
    band,=[d for d in first['bands'] if F(d['lo'])<=x<F(d['hi'])]
    info=route['pair4']
    if 'retention' not in info:return
    # Reuse cache, group, identity and order-term checks. A midpoint selected
    # from the first book must not move when the second book splits that band.
    match=focuspair.assess(info,report['bid_start_ms'],report['bid_end_ms'],chosen,
                           report['wear_screen'],route.get('first_groups'),anchor_x=x)
    check(match.get('support')=='eight_outer_only' and match['first_prices']==band['prices'])
    depth,=focusfloor.index(first['first_curve'],1)(x)
    second,held=focusfloor.index(info['retention'],2)(x)
    check(depth==band['depth'] and min(depth)>=5 and held==match['original_orders']
          and [min(5,n) for n in second]==match['second_top'])
    flow=focusflow.summarize(match)
    check(all(n<=s['public'] for n,s in zip(depth,report['first_page']))
          and all(n<=s['public'] for n,s in zip(second,pair['second_page'])))
    report['anchor8']=dict(status={'original_twice':'same_five','terms_short':'terms_short',
                                   'buyer_short':'buyer_short'}[match['status']],
        normalized_mean=str(x),first_interval=[str(lo),str(hi)],
        first=depth,second=second,original_top_accounts=match['original_accounts'],
        unchanged_top_orders=held,min_remaining_second=flow['min_remaining_second'],
        distinct_across_four=match['distinct_across_four'],hypothetical_slots=2,
        verified_buyers=0,fee_verified=False,ten_locked=False,execution_verified=False,
        independent_samples_added=0,net_ev_usd=None)
