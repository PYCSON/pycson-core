"""First-book shortages at discrete B complements. No bid identifiers leave RAM."""
from bisect import bisect_right
from fractions import Fraction as F
from itertools import combinations
import focuswear, focuspair, join
from verify import check, EDGES


def curve(page, original=None):
    """Complete first depth, or second depth and unchanged top-five at each x."""
    pages=(page,) if original is None else (page,original)
    ends=sorted({*focuswear.BASE,*(x for p in pages for r in p.values() for x in r[2])})
    result=[]
    for a in ends[:-1]:
        users=[set() for _ in range(4)]
        for i,u,(lo,hi),*_ in page.values():
            if lo<=a<hi:users[i].add(u)
        cell=[list(map(len,users))]
        if original is not None:
            first=focuspair.ladder(original,a)
            second=focuspair.ladder(page,a)
            cell.append([sum(q.get(u)==(price,k) and original[k]==page[k]
                             for u,(price,k) in p.items()) for p,q in zip(first,second)])
        if not result or result[-1][1:]!=cell:result.append([str(a),*cell])
    return result


def shortage(depth):
    return [max(0,5-d) for d in depth]


def probe_needed(first):
    # Limit extra reads to exactly one missing account on an otherwise short book.
    return min(sum(shortage(d)) for _,d in first)==1


def index(rows,width):
    check(1<=len(rows)<=1201)
    starts=[F(row[0]) for row in rows]
    check(starts[0]==focuswear.BASE[0] and starts[-1]<focuswear.BASE[1]
          and all(a<b for a,b in zip(starts,starts[1:])))
    for row in rows:
        check(len(row)==width+1 and all(len(lst)==4 and all(
            type(n) is int and 0<=n<=300 for n in lst) for lst in row[1:]))
    return lambda x:rows[bisect_right(starts,x)-1][1:]


def minimum(chosen):
    from focusbook import INPUTS
    def low(name):
        _,a,b,j=join.SPECS[name]
        return (max(a,EDGES[j])-a)/(b-a)
    return (sum(t.wear for t in chosen)+2*min(map(low,INPUTS)))/10


def diagnose(rows,chosen,pool):
    """Nearest diagnostic pair fixed without looking at the second read or tape."""
    read=index(rows,1)
    used={t.bucket for t in chosen}
    check(len(chosen)==len(used)==8)
    spare=[t for t in pool if t.bucket not in used]
    check(len(spare)<=150)
    total=sum(t.wear for t in chosen)
    gallery=sum(t.family==0 for t in chosen)
    peak=[0]*4
    best=None
    count=0
    for r,s in combinations(spare,2):
        if r.bucket==s.bucket or r.base and s.base:continue
        if not 1<=gallery+(r.family==0)+(s.family==0)<=9:continue
        x=(total+r.wear+s.wear)/10
        if not focuswear.BASE[0]<=x<focuswear.BASE[1]:continue
        depth,=read(x)
        count+=1
        peak=list(map(max,peak,depth))
        gap=shortage(depth)
        rank=sum(gap),max(gap),r.cost+s.cost,sorted((r.key,s.key))
        if best is None or rank<best[0]:best=rank,x,depth,(r,s)
    out=dict(b_pairs=count,ten_locked=False,independent_samples_added=0,net_ev_usd=None)
    if not best:return dict(out,status='no_material_pair'),()
    rank,x,depth,pair=best
    out.update(peak_separately=peak,missing_total=rank[0])
    if not rank[0]:return dict(out,status='use_original_selection'),()
    out.update(status='short',x=str(x),first=depth,missing=shortage(depth))
    return out,pair


def attach(db,pin,stop,report,route,chosen,lots,keys):
    import focusmid, ten
    info=route['wear4']
    if 'first_curve' not in info or info.get('conflict'):return
    from focusbook import INPUTS
    allowed={n for n,name in db.execute("select n,name from instrument") if name in INPUTS}
    check(all(keys[r.key][0] in allowed for r in lots))
    result,pair=diagnose(info['first_curve'],chosen,lots)
    report['b_depth']=result
    if not pair:return
    lost=ten.losses(db,pin,pin.end,stop,pair)
    if lost:
        result['supplement_losses']=len(lost)
        return
    outcome=report['pair4']
    raw=route['pair4']
    if ('bounds' not in outcome or 'retention' not in raw or
        outcome.get('midpoint',{}).get('status')!='visible'):return
    proof=focusmid.verify(raw['midpoint'],outcome['bounds'],report['ask_start_ms'],keys,chosen,pair)
    result['midpoint']=proof
    if proof['status']!='visible':return
    second,same=index(raw['retention'],2)(F(result['x']))
    check(all(n<=min(5,a,b) for n,a,b in zip(same,result['first'],second)))
    result.update(second=second,unchanged_top5=same,missing_again=shortage(second))
    return pair
