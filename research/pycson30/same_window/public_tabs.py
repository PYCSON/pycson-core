"""Offline bounds for one public display sequence. Never add to the order book."""
from collections import Counter
from fractions import Fraction as F
import json
import re
from pathlib import Path
import sys

import focusbook
import focuswear
from join import SPECS
from verify import EDGES, GUARD, check, uniq


def urls():
    return ['https://waxpeer.com/'+re.sub('[^a-z0-9]+','-',name.lower()).strip('-')+'/item'
            for name in (*focusbook.INPUTS[:2],*focusbook.OUTPUTS)]


def timing(d):
    mat,books=d['material_reads_ms'],d['buy_tab_reads_ms_count']
    check(len(mat)==3 and len(books)==2)
    last=0
    for i,part in enumerate((mat[0],books[0],mat[1],books[1],mat[2])):
        check(len(part)==(4 if i%2 else 2))
        for row in part:
            check(len(row)==2+i%2 and all(type(n)is int and n>=0 for n in row))
            check(last<=row[0]<row[1])
        last=max(r[1] for r in part)
    check(min(r[0] for r in mat[0])==0)
    # Millisecond ties do not establish strict chronological separation.
    gaps=[min(r[0] for r in b)-max(r[1] for r in a)
          for a,b in zip((mat[0],books[0],mat[1],books[1]),(books[0],mat[1],books[1],mat[2]))]
    return dict(span_ms=last,gaps_ms=gaps,within_30s=last<=30000,
                strict_display_gaps=all(g>0 for g in gaps),
                both_buy_tab_starts_clear_1s=all(g>1000 for g in gaps[::2]))


def fixed_rows(d):
    rows=d['rows']
    check(type(d['distinct_listing_numbers']) is int and d['distinct_listing_numbers']==len(rows))
    for row in rows:
        kind,w,p,flag,k,m,e=row
        check(all(type(n)is int for n in (kind,w,p,k,m,e)) and type(flag)is bool)
        check(kind in (0,1) and p>0 and m>=0 and e>=0 and -1<=k<=7)
        grade=SPECS[focusbook.INPUTS[kind]][3]
        check(EDGES[grade]<=F(w,10000)<EDGES[grade+1])
    counts=Counter((r[0],r[1]) for r in rows)
    # Reconstruct the decision from the first display only. Do not replace losses.
    pins=[]
    for kind,n in enumerate((2,6)):
        eligible=[r for r in rows if r[0]==kind and r[3] and counts[kind,r[1]]==1]
        pins.extend(sorted(eligible,key=lambda r:r[1])[:n])
    check([r[4] for r in pins]==list(range(8)) and sum(r[4]>=0 for r in rows)==8)
    return pins


def wear_limit(pins):
    # Conditional on <=1 displayed unit of error. Relax both supplements
    # to the entire three-title input set, including items never listed.
    def normalize(name,w):
        _,a,b,_=SPECS[name]
        return (w-a)/(b-a)
    def low(name):
        grade=SPECS[name][3]
        return normalize(name,EDGES[grade])
    def total(delta):
        return sum(max(low(focusbook.INPUTS[k]),normalize(focusbook.INPUTS[k],F(w+delta,10000)))
                   for k,w,*_ in pins)
    least=min(map(low,focusbook.INPUTS))
    lower=max(focuswear.BASE[0],(total(-1)+2*least)/10)
    hi=focuswear.BASE[1]
    # If float_max <= this floor, x is outside the protected half-open band.
    cut=[a+b*lower+GUARD for a,b in focuswear.TRANS]
    return dict(display_normalized_sum=str(total(0)),two_min_each=str(least),
                outer_mean=[str(lower),str(hi)],outer_empty=lower>=hi,
                excluded_float_max_through=[str(y) for y in cut],
                excluded_floor_6dp=[f'{int(y*10**6)/10**6:.6f}' for y in cut])


def audit(d):
    check(d['source']=='waxpeer_visible_tabs' and d['urls']==urls())
    clock=timing(d)
    pins=fixed_rows(d)
    counts=[[r[2] for r in page] for page in d['buy_tab_reads_ms_count']]
    return dict(display_timing=clock,display_pinned_cents=sum(r[2] for r in pins),
                mid=sum(r[5]==1 for r in pins),end=sum(r[6]==1 for r in pins),
                both=sum(r[5]==r[6]==1 for r in pins),counts=counts,
                conditional_headroom=[min(a,b)-5 for a,b in zip(*counts)],
                wear_if_pins_valid=wear_limit(pins),orders_observed=False,
                verified_buyers=[0]*4,independent_windows_added=0,fee_verified=False,
                ten_locked=False,net_ev_usd=None)


if __name__=='__main__':
    obj=json.loads(Path(sys.argv[1]).read_text(encoding='utf8'),object_pairs_hook=uniq)
    print(json.dumps(audit(obj),indent=2))
