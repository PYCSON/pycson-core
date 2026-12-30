"""Separate evidence for progressing fills on the original five bids per product."""
from verify import check


def trace(first,second,left,right):
    cells=[]
    active=set()
    for p,q in zip(first,second):
        row=[]
        for user,(price,key) in p.items():
            cell=None
            if q.get(user)==(price,key):
                old,new=left[key],right[key]
                # Product, account, wear interval, price, lock permission,
                # amount and raw normalized filters must all match.
                if old[:4]==new[:4] and old[5]==new[5] and old[6][::2]==new[6][::2]:
                    amount,filled,_=old[6]
                    later=new[6][1]
                    if (0<=filled<=later<amount<=250 and
                        old[4]==amount-filled and new[4]==amount-later):
                        cell=[amount,filled,later]
                        if later>filled:active.add(user)
            row.append(cell)
        cells.append(row)
    return dict(counts=cells,active_accounts=len(active))


def summarize(band):
    record=band['fill_trace']
    cells=record['counts']
    check(len(cells)==len(band['first_prices'])==4)
    held=[]
    moved=[]
    behind=[]
    minimum=[]
    for i,(row,prices) in enumerate(zip(cells,band['first_prices'])):
        check(len(row)==len(prices)==5 and prices==sorted(prices,reverse=True))
        eligible=[]
        changing=[]
        for j,v in enumerate(row):
            if v is None:continue
            check(len(v)==3 and all(type(x)is int for x in v))
            amount,before,after=v
            check(0<=before<=after<amount<=250)
            eligible.append(amount-after)
            if before<after:changing.append(j)
        check(len(changing)==band['increased_filled'][i])
        check(len(eligible)==band['original_orders'][i]+len(changing))
        held.append(len(eligible))
        moved.append(len(changing))
        # A tie for highest price cannot establish activity below the best.
        behind.append(sum(prices[j]<prices[0] for j in changing))
        minimum.append(min(eligible,default=0))
    active=record['active_accounts']
    check(type(active)is int and max(moved)<=active<=min(sum(moved),band['distinct_across_four']))
    if min(held)==5:
        check(min(a-b for row in cells for a,b,c in row)==band['min_remaining'])
    return dict(original_with_balance=held,progressing=moved,below_best=behind,
                active_accounts=active,min_remaining_second=minimum)


def attach(report):
    """Called only after the existing material, cache, clock and stream checks."""
    pair=report['pair4']
    if 'fill_trace' not in pair:return
    details=summarize(pair)
    del pair['fill_trace']
    wear=report['wear_screen']
    mid=pair.get('midpoint',{})
    ten=pair.get('support')=='ten'
    if (mid.get('status')!='visible' or mid['base']['held']!=8 or
        wear['status'] not in ('ten_screen','outer_only') or
        (ten and mid['supplements']['held']!=2)):
        status='materials_unproven'
    elif min(details['original_with_balance'])<5:status='original_short'
    elif not any(details['progressing']):status='unchanged'
    elif not all(details['progressing']):status='partial'
    else:status='four_moving'
    flow=dict(details,status=status,independent_samples_added=0,execution_verified=False,
              order_event_times_known=False,fee_verified=False,net_ev_usd=None)
    # Retain the original selection and prices. No second-pass optimization.
    if status=='four_moving' and ten:
        flow['pressure_only']=wear['pressure_only']
    pair['flow4']=flow
