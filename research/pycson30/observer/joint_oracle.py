"""Independent exhaustive synthetic check for a fixed ten across two reads."""
from itertools import combinations
from fractions import Fraction as F
from collections import Counter
import math,json,ten,waxjoint

def fixture():
    lots=[ten.Lot(str(i),i%2,2960,F(365+3*i,1000),i<12,
              (i%2,i),1,55,0,0,'B') for i in range(16)]
    pair=[]
    for side in (0,1):
        rows=[];gross=[]
        for i in range(4):
            high=(i//2==side)
            for j in range(5):
                p=(43000 if high else 27000)+(4-j)*1000
                k=1+5*i+j
                gross.append([i,p])
                if k==20:continue  # one unresolved order, used for a ceiling only
                rows.append([i,'%032x'%k,'%032x'%(k+100),p,1,None,False])
        pair.append(dict(rows=rows,gross=sorted(gross,key=lambda v:-v[1]),
             pages=[[False,None,20]],raw=[{'raw':5} for _ in range(4)]))
    return lots,pair,lots[:8]+lots[12:14]

def run():
    lots,pair,picked=fixture()
    report=waxjoint.audit(pair,lots,picked,3)
    assert report['status']=='complete'
    counted=Counter()
    # Every float is guarded, all ten prices are 2.960. Enumerate combinations
    # directly and compute the expected dollars by hand, independent of search.
    for ids in combinations(range(16),10):
        kept=sum(i<12 for i in ids)
        if kept in (8,9):
            counted[kept,sum(i%2==0 for i in ids)]+=1
    spend=(F('29.60')*F('1.039')+F('.35'))*(1+F(14,7300))
    results={}
    for fee in (6,2):
        totals=Counter()
        worst=[]
        for (held,g),count in counted.items():
            flags=[]
            net4=[]
            for h in (g,10-g):
                gross=27+F(16*h,10)
                def cash(n):return ((gross+n)*F(100-fee,100)*F('.985')*F('.99')-F('.99'))*F('.99')-spend
                a,b,c=map(cash,(2,1,0))
                def ok(d):return a>=1+d and b>d and c>=d
                flags.append((b>=-1,ok(0),ok(spend/100)))
                net4.append(c-spend/100)
            worst.append(min(net4))
            for j in (0,1):totals['read_'+str(j+1)+'_stress']+=count*flags[j][2]
            for j,name in enumerate(('stage','strict','stress')):
                totals[name]+=count*all(f[j] for f in flags)
        r=report['all_initial_mixes']['fee'+str(fee)]
        for key in ('stage','strict','stress'):assert r['joint_'+key+'_excluded']==(totals[key]==0)
        assert r['separate_stress_excluded']==[totals['read_'+str(j)+'_stress']==0 for j in (1,2)]
        assert r['negative_worst_read_fourth_upper_usd']==(math.ceil(max(worst)*10**6)/10**6 if max(worst)<0 else None)
        results[fee]=dict(totals)
    return dict(synthetic_only=True,combinations={str(n)+'+'+str(10-n):sum(v for (a,_),v in counted.items() if a==n)
                for n in (8,9)},relaxed_not_ruled_out=results,diagnostic=report)

if __name__=='__main__':print(json.dumps(run(),indent=2))
