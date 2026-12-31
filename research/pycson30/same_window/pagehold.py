"""Check exact first-read orders anywhere on the already fetched second page."""
from fractions import Fraction as F
import focuswear
from verify import check


def observe(first, second, left, right):
    # right is keyed by order after self, schema, funding-quantity, buyer
    # format and filter checks. Equal full rows imply identical wear support.
    if any(len(d)!=5 for d in first+second):return None
    counts=[]
    for initial,now in zip(first,second):
        displaced=shadowed=0
        for user,slot in initial.items():
            _,key=slot
            if key not in right or left[key]!=right[key]:return None
            if user not in now:displaced+=1
            elif now[user]!=slot:shadowed+=1
        counts.append([displaced,shadowed])
    if not any(sum(v) for v in counts):return None
    return dict(counts=counts,prices=[[p for p,k in d.values()] for d in second])


def attach(report,info):
    """Only after the original midpoint, close, anchor and stream gates."""
    pair=report['pair4']
    close=pair.get('closing',{})
    mid=pair.get('midpoint',{})
    if ('page5' not in info or report.get('retained')!=8 or
        mid.get('status')!='visible' or close.get('status')!='visible' or
        pair.get('bounds')!=info['bounds'] or info['status']!='read_twice'):return
    n=close.get('bracketed_items')
    wear=report['wear_screen']
    if n==10 and wear['status']=='ten_screen' and pair.get('support')=='ten':
        decision=pair
    elif n==8 and wear['status']=='outer_only' and pair['status']=='outer_only':
        decision=report.get('anchor8',{})
    else:return
    if decision.get('status') not in ('buyer_short','terms_short'):return
    x=F(decision['normalized_mean'])
    bands=[d for d in info['bands'] if F(d['lo'])<=x<F(d['hi'])]
    check(len(bands)==1)
    band=bands[0]
    proof=info['page5'].get(band['lo'])
    if not proof:return
    check(set(proof)=={'counts','prices'} and len(proof['counts'])==len(proof['prices'])==4)
    check(band['second_top']==[5]*4 and band['increased_filled']==[0]*4)
    check(band['original_orders']==decision.get('original_orders',decision.get('unchanged_top_orders'))
          and band['original_accounts']==decision.get('original_accounts',decision.get('original_top_accounts')))
    for i,(out,other) in enumerate(proof['counts']):
        check(all(type(v) is int and 0<=v<=5 for v in (out,other)))
        check(5-out==band['original_accounts'][i] and 5-out-other==band['original_orders'][i])
        page=pair['second_page'][i]
        check(page['before_uuid']>=5+out+other and page['public']-page['own']-page['invalid']>=5+out+other)
        current=proof['prices'][i]
        prior=band['first_prices'][i]
        # All five distinct first buyers remain. Their best prices cannot fall.
        check(len(current)==len(prior)==5 and current==sorted(current,reverse=True)
              and all(type(p) is int and 0<q<=p<10**9 for p,q in zip(current,prior)))
    check(min(band['original_orders'])<5 and 1<=band['min_remaining']<=250)
    evidence=dict(status='originals_on_page',items=n,normalized_mean=str(x),
                  original_orders=[5]*4,still_top=band['original_orders'],
                  outside_top=[row[0] for row in proof['counts']],
                  same_account_other_order=[row[1] for row in proof['counts']],
                  minimum_original_remaining=band['min_remaining'],
                  fee_verified=False,ten_locked=False,verified_buyers=0,
                  execution_verified=False,independent_samples_added=0,net_ev_usd=None)
    if n==10:
        check(band['first_prices']==wear['top5_mills'] and x==F(wear['normalized_mean']))
        # Keep both pressure calculations separate. Never substitute better B2
        # prices for a failed B1 line. Concentration can worsen as prices rise.
        def pressure(prices):
            return [focuswear.pressure(prices,wear['gallery'],wear['face_mills'],s) for s in (6,2)]
        first=pressure(band['first_prices'])
        second=pressure(proof['prices'])
        check(first==wear['pressure_only'])
        evidence.update(pressure_only=dict(first=first,second=second,
                        both_stressed_6=first[0]['stress_line'] and second[0]['stress_line']))
    report['page5']=evidence
