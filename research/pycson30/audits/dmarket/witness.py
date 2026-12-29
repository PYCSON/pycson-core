"""Construct indistinguishable synthetic observations. No DMarket network or EV."""
from itertools import product
from collections import Counter
import json
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'observer'))
import waxscan as scan
from waxwire import NAMES


def frame(round_index,keep,reissue=False):
    # All twenty tickets are distinct and eligible, each for exactly one unit.
    # Both readings of a round have identical owners and tickets. At C, some
    # positions can turn over. Every changed position remains unchanged at D.
    rows=[]
    for i in range(4):
        for j in range(5):
            slot=5*i+j+1
            moved=bool(round_index and j>=keep[i])
            ticket=slot+20*moved
            owner=slot+20*(moved and not reissue)
            rows.append([i,format(ticket,'032x'),format(100+owner,'032x'),
                         10000+1000*i,1,None,False])
    return rows


def visible(rows):
    # Stronger than either documented aggregate: reveal *every* order's
    # title, bid (synthetic USD cents), exact remaining units and terms.
    # No assumption about the venue's price grouping or rounding is needed.
    return Counter((NAMES[i],p,q,json.dumps(span),allow) for i,_,_,p,q,span,allow in rows)


def check_case(keep,reissue=False):
    base=visible(frame(0,keep))
    owners=tickets=None
    for n in range(3):
        a,b=(frame(n,keep,reissue) for _ in range(2))
        for rows in (a,b):
            if visible(rows)!=base or list(map(len,scan.ranked(rows)))!=[5]*4:
                raise AssertionError('visible book changed')
        # Only use the project's equality and matching predicates.
        # Numeric values never enter Waxpeer fees or any EV calculation.
        agreed=scan.match(a,b)
        keys=set(map(scan.seatkey,agreed))
        people={(r[0],r[2]) for r in agreed}
        if len(people)!=20 or len(keys)!=20:raise AssertionError('within-pair change')
        owners=people if owners is None else owners & people
        tickets=keys if tickets is None else tickets & keys
    def counts(items):
        return tuple(sum(k[0]==i for k in items) for i in range(4))
    return counts(owners),counts(tickets)


def audit():
    histogram=Counter()
    for keep in product(range(6),repeat=4):
        owners,tickets=check_case(keep)
        if not owners==tickets==keep:raise AssertionError('unexpected joint depth')
        histogram[min(tickets)]+=1
    return dict(synthetic=True,real_windows_added=0,executed=False,net_ev=None,
                products=list(NAMES),paired_rounds=3,buyers_each_product_each_read=5,
                same_observable_order_multiset=True,
                possible_joint_depth_vectors=sum(histogram.values()),
                vectors_by_weakest_product={str(i):histogram[i] for i in range(6)},
                unchanged_accounts_reissued_tickets=check_case((0,)*4,True),
                guaranteed_common_buyers_per_product=0,
                guaranteed_common_tickets_per_product=0)


if __name__=='__main__':
    print(json.dumps(audit(),sort_keys=True,indent=2,ensure_ascii=False))
