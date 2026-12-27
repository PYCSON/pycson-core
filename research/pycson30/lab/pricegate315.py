"""Synthetic replacement thresholds on dated order ranks. No imputed inventory."""
from collections import Counter
import json
from pathlib import Path
import sys

import venue315 as v
s = v.s


def discount(pool,universe,slots,rank):
    if slots not in (1,2) or rank not in (3,4) or any(x.marked for x in pool):
        raise ValueError('replacement scenario')
    def trial(points):
        ratio=points/1000
        z,picks=s.solve(pool,universe,rank=rank,guard=True,
                        discount=(slots,ratio) if points else (0,0.))
        q=[val+s.C.fixed if val is not None else None for val in z['net'][:4]]
        hits=[x for x in picks if x.marked]
        expected=slots if points else 0
        if len(hits)!=expected:
            raise ArithmeticError('marks')
        cap=sum(x.face/(1.02 if x.venue=='proxy' else 1) for x in hits)
        extra={}
        if slots==2 and points==200 and all(x.venue=='proxy' for x in picks) and q[3] is not None:
            base=sum(s.unit(x,0.,0.) for x in picks if not x.marked)
            extra=dict(eight=base,source_counts=dict(Counter(x.source for x in picks)),
                normalized=z['normalized'],room=z['room'],sensitivity=[
                dict(cut=f,net3=q[2]+f*base,net4=q[3]+f*base,
                     max_two_3=cap+(min(q[1]-1,q[2])+f*base)/(1.02*s.HOLD),
                     max_two_4=cap+(min(q[1]-1,q[2],q[3])+f*base)/(1.02*s.HOLD))
                for f in (0.,.04,.06)])
        return dict(**extra,points=points,net=q,passed=q[1]>=1 and q[2]>1e-7 and (rank==3 or q[3]>=0),
                    mix=z['mix'],materials=z['materials'],peak=z['peak'],
                    replaced=dict(Counter(x.title for x in hits)),face_before=cap/(1-ratio),
                    face_after=cap,spend=z['cost']-s.C.fixed)
    twenty=trial(200)
    low,high=(0,200) if twenty['passed'] else (200,600)
    right=twenty if high==200 else trial(high)
    if not right['passed']:
        return dict(twenty=twenty,limit=right)
    left=twenty if low==200 else trial(0)
    if left['passed']:
        return dict(twenty=twenty,first=left)
    while high-low>1:
        middle=(high+low)//2
        probe=trial(middle)
        if probe['passed']:
            right,high=probe,middle
        else:
            left,low=probe,middle
    return dict(twenty=twenty,previous=left,first=right)


def screen(feed,schema,book,base):
    gr={x.name:x.group for x in base}
    cash=v.intake([x for x in feed['cash'] if x[0].rsplit(' (',1)[0] in gr],gr,schema,{'LIS','Land'})
    spot,_=v.i.unique_to(cash,[])
    wax=v.intake(feed['wallet'],gr,schema,{'W'})
    add,_=v.i.unique_to(wax,cash)
    # Put fixed sale charge into each outcome for the concentration calculation.
    # The solver also subtracts this constant once, restored after optimization.
    ladder=v.order_depth(book)
    sub={n:[p/s.C.sell for p,_ in seq] for n,seq in ladder.items() if len(seq)>=3 and seq[2][0]>=12}
    return {str(rank)+'_'+str(n):discount(spot+add,sub,n,rank)
            for rank in (3,4) for n in (1,2)}


if __name__=='__main__':
    data=json.loads(Path(sys.argv.pop()).read_text(encoding='utf-8-sig'))
    _,schema,book,base,*_=v.i.inputs()
    print(json.dumps(screen(data,schema,book,base),ensure_ascii=False,indent=2,allow_nan=False))
