"""Necessary wear bounds for scheduling only. Never supplies a candidate."""
from fractions import Fraction as F
import join
from verify import check


def bounds(rows,names):
    # Use the same float32 bucket as ten.material. Two listings with one
    # bucket can contribute at most one item, even at different prices.
    families=[{},{}]
    for row in rows:
        shape=join.shape(row,names)
        if not shape:continue
        family,x,name,bits=shape
        bucket=(name,bits)
        low,high=families[family].get(bucket,(x,x))
        families[family][bucket]=min(low,x),max(high,x)
    # Relax all price, history and base/supplement constraints. An empty
    # intersection rules out even this more generous ten-item problem.
    sums=[]
    for buckets in families:
        low=sorted(a for a,b in buckets.values())[:9]
        high=sorted((b for a,b in buckets.values()),reverse=True)[:9]
        sums.append({n:(sum(low[:n]),sum(high[:n])) for n in range(1,len(low)+1)})
    return [(g,(lo+sums[1][10-g][0])/10,(hi+sums[1][10-g][1])/10)
            for g,(lo,hi) in sums[0].items() if 10-g in sums[1]]


def live(material):
    rows=([r['name'],None,r['mills'],r['wear'],r['paint'],r['seed'],r['delivery']]
          for r in material)
    return bounds(rows,{r['name']:r['name'] for r in material})


def intersects(ranges,a,b):
    # The maximum from actual listings is attainable. The buyer's
    # protected upper threshold is excluded.
    return any(lo<b and hi>=a for _,lo,hi in ranges)


def encode(ranges):
    return [[g,str(lo),str(hi)] for g,lo,hi in ranges]


def verify(gap,wear,frame,names):
    import focuswear
    ranges=bounds(join.read_frame('asks',frame[5],frame[6]).values(),names)
    check(encode(ranges)==gap['ranges'] and intersects(ranges,*focuswear.BASE))
    check(wear['bands'] and min(wear['closest'])>=5 and min(gap['closest'])<5)
    for band in wear['bands']:
        a,b=F(band['lo']),F(band['hi'])
        check(focuswear.BASE[0]<=a<b<=focuswear.BASE[1] and not intersects(ranges,a,b))
