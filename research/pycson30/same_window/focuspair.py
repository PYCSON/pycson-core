"""Two separately timed four-name reads inside one material bracket. Only store aggregates."""
from fractions import Fraction as F
from itertools import pairwise
import focusbook
import focuswear
import focusflow
from verify import check


def ladder(page,x):
    books=[{} for _ in range(4)]
    for key,(i,user,(lo,hi),price,*_) in page.items():
        if lo<=x<hi:
            old=books[i].get(user)
            if not old or price>old[0]:books[i][user]=(price,key)
    # Preserve the page's priority within a tie, never compare aliases.
    return [dict(sorted(d.items(),key=lambda t:-t[1][0])[:5]) for d in books]


def compare(left,right,*,page_check=False):
    if any(left[k][:2]!=right[k][:2] for k in left.keys()&right.keys()):
        return dict(status='order_conflict')
    cuts=sorted({*focuswear.BASE,*(x for page in (left,right) for r in page.values() for x in r[2])})
    bands=[]
    held={}
    for a,b in pairwise(cuts):
        first=ladder(left,a)
        if min(map(len,first))<5:continue
        second=ladder(right,a)
        if page_check:
            import pagehold
            proof=pagehold.observe(first,second,left,right)
            if proof:held[str(a)]=proof
        same=[]
        terms=[]
        trace=focusflow.trace(first,second,left,right)
        fills=[sum(cell is not None and cell[1]<cell[2] for cell in row)
               for row in trace['counts']]
        for p,q in zip(first,second):
            same.append(len(p.keys()&q.keys()))
            terms.append(sum(q.get(u)==(price,k) and left[k]==right[k]
                             for u,(price,k) in p.items()))
        bands.append(dict(fill_trace=trace,increased_filled=fills,lo=str(a),hi=str(b),second_top=list(map(len,second)),
            original_accounts=same,original_orders=terms,
            distinct_across_four=len(set().union(*first)),
            first_prices=[[p for p,k in d.values()] for d in first],
            min_remaining=min(left[k][4] for d in first for p,k in d.values())))
    result=dict(status='read_twice',bands=bands)
    if held:result['page5']=held
    return result


def assess(info,start,stop,chosen,wear,groups=None,*,anchor_x=None):
    result=dict(status=info['status'],execution_verified=False,verified_buyers=0,
                fee_verified=False,independent_samples_added=0,net_ev_usd=None)
    if info['status']!='read_twice':
        check(info['status'] in ('no_anchor','first_short','budget','clock_or_cache','late',
                                 'self_changed','order_conflict'))
        return result
    a,b,c,d=info['bounds']
    if not (start<=a<=b and b+1000<c<=d<=stop):
        return dict(result,status='clock_or_cache')
    import focusgroups
    second=info.get('second_groups')
    check(bool(groups)==bool(second))
    focusgroups.audit(info['second_page'],second)
    if groups:
        check([g[0] for g in groups]==[g[0] for g in second])
        check(a<=groups[0][1]<=groups[-1][2]<=b and c<=second[0][1]<=second[-1][2]<=d)
        result.update(second_groups=second,atomic_snapshot=False)
    result.update(bounds=info['bounds'],second_page=info['second_page'],
                  cache_clearance_ms=c-b-1000)
    # Select by first-page eligibility and the B material prefix alone.
    # A missing first order never permits switching to another band.
    ten=wear['status']=='ten_screen'
    low=sum(r.wear for r in chosen)/10
    floor=F(wear.get('min_mean',low))
    if 'min_mean' in wear and not info['bands']:return dict(result,status='first_short')
    if anchor_x is not None:
        check(wear['status']=='outer_only' and floor<=anchor_x<=low+F(1,5))
    elif 'min_mean' in wear and not ten:return dict(result,status=wear['status'])
    for band in info['bands']:
        lo,hi=F(band['lo']),F(band['hi'])
        check(focuswear.BASE[0]<=lo<hi<=focuswear.BASE[1])
        x=F(wear['normalized_mean']) if ten else max(floor,lo)
        if anchor_x is not None:x=anchor_x
        if not lo<=x<hi or x>low+F(1,5):continue
        check(set(band)-{'fill_trace'}=={'lo','hi','second_top','original_accounts','original_orders',
                          'distinct_across_four','first_prices','min_remaining','increased_filled'})
        check(all(len(band[k])==4 and all(type(v) is int and 0<=v<=5 for v in band[k])
                  for k in ('second_top','original_accounts','original_orders','increased_filled')))
        check(all(n+f<=m<=d for n,f,m,d in zip(band['original_orders'],band['increased_filled'],
                                               band['original_accounts'],band['second_top'])))
        if ten:check(band['first_prices']==wear['top5_mills'])
        result.update(band,normalized_mean=str(x),support='ten' if ten else 'eight_outer_only')
        if min(band['original_accounts'])<5:return dict(result,status='buyer_short')
        if min(band['original_orders'])<5:return dict(result,status='terms_short')
        if ten:result['pressure_only']=wear['pressure_only']
        return dict(result,status='original_twice')
    return dict(result,status='no_shared_support')
