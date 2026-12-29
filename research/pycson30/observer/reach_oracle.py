"""Independent exhaustive test for a synthetic two-book fixture, no market IO."""
from itertools import combinations
from fractions import Fraction as F
from collections import Counter
import json,math
import waxreach,ten

def fixture():
    lots=[]
    for i,w in enumerate([310,330,340,352,361,389,392,403,414,429,448,467,479,487,310,320,398,480]):
        # The fifteenth row is another listing for the same first item.
        lots.append(ten.Lot(str(i),i%2,3040+(i*91)%380,F(w,1000),i<14,
              (i%2,w),1,None,0,0,'B'))
    a=[]
    for i in range(4):
        for j in range(4 if i==3 else 5):
            k=i*10+j+1
            a.append([i,k,k,k,'uuid',1,None,False,40500-j*1450+i*200])
    # Same spelling on multiple distinct orders. Only low wear makes order
    # 53 usable. The second product's extra bid is a singleton.
    a.extend([[3,51,60,60,'opaque',2,None,False,28000],
              [3,52,60,60,'opaque',1,[.206,1],False,36500],
              [0,53,60,60,'opaque',1,[0,.276],False,30000],
              [1,54,70,70,'opaque',1,None,False,45000]])
    b=[r.copy() for r in a]
    b[-4][-1]=24000
    b[-3][-1]=33500
    return lots,a,b

def run():
    lots,a,b=fixture()
    answer=waxreach.audit(lots,a,b,F(37,100),budget=8)
    assert answer['status']=='complete'
    counts=Counter()
    # Work in integer wear ticks, without consulting the live interval engine.
    best={}
    for idx in combinations(range(18),10):
        if 0 in idx and 14 in idx:continue
        held=sum(i<14 for i in idx)
        if held not in (8,9):continue
        g=sum(i%2==0 for i in idx)
        w=sum(int(lots[i].wear*1000) for i in idx)
        assert 3010<=w and w*182624<94875*10000 and 1<=g<=9
        # .730496 * mean < .2755 ; .5 * mean >= .2065
        low=730496*w<275500*10000
        high=w>=4130
        cost=sum(lots[i].cost for i in idx)
        counts[str(held)+'+'+str(10-held)]+=1
        key=(g,low,high)
        best[key]=min(cost,best.get(key,cost))
    checks={}
    for policy in ('all_labels','reused_only'):
        # Below the lower boundary the symbol repeats on items 1 and 4.
        # Above the upper boundary the same symbol repeats twice on item 4.
        spans=[k for k in best if policy=='all_labels' or k[1] or k[2]]
        assert len(spans)==answer[policy]['band_mix_count']
        for fee in (2,6):
            trials=[]
            for g,low,high in spans:
                books=[[40500-1450*j+i*200 for j in range(4 if i==3 else 5)] for i in range(4)]
                if policy=='all_labels':books[1].insert(0,45000)
                books[3].append(33500 if high else 24000)
                paid=(F(best[g,low,high],1000)*F('1.039')+F('.35'))*(1+F(14,7300))
                out=[]
                for j in [2,3,4]:
                    gross=sum(w*b[j] for w,b in zip((g,g,10-g,10-g),books))
                    out.append((F(gross,20000)*F(100-fee,100)*F('.985')*F('.99')-F('.99'))*F('.99')-paid)
                trials.append((out,paid/100))
            r=answer[policy]['fee'+str(fee)]
            def fails(mult):
                return all(a-z*mult<1 or d-z*mult<=0 or c-z*mult<0 for (a,d,c),z in trials)
            assert r['strict_excluded']==fails(0) and r['stress_excluded']==fails(1)
            assert r['stage_excluded']==all(d < -1 for (a0,d,c),z in trials)
            for field,value in [('third_negative_ceiling_usd',max(v[1] for v,z in trials)),
                                ('stressed_fourth_negative_ceiling_usd',max(v[2]-z for v,z in trials))]:
                assert r[field]==(math.ceil(value*1000000)/1000000 if value<0 else None)
            checks[policy+str(fee)]=len(spans)
    return dict(synthetic=True,verified_combinations=dict(counts),matched_band_mixes=checks,diagnostic=answer)

if __name__=='__main__':print(json.dumps(run(),indent=2))
