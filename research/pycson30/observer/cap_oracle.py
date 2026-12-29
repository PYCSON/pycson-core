"""Independent exhaustive artificial market. All integer grids here are test inputs."""
import json
from itertools import combinations
from fractions import Fraction as F
import ten,waxcap as wc,waxscan as s
import cap_probe as c,test_wax as t

def make_front(rows):
    a=t.w.collect([],rows,set())
    return [[t.w.NAMES.index(r['name']),r['price']] for r in rows],[
        [i,'%032x'%k,('%032x'%int(u[-12:],16)),p,q,w,l] for i,k,u,p,q,w,l in a['rows']],a['raw']

def generate():
    # Thousands of different wears per basket are unnecessary. Unique wear
    # points are used per material, with cheaper ones at the low end.
    wear=[308,451,325,469,343,487,361,503,379,519,397,536,415,554,433,572,
          269,477,292,486,315,495,338,504]
    items=[]
    for i,w in enumerate(wear):
        price=(3250 if i<16 else 2760)+i*10
        items.append(ten.Lot(str(i),int(i%4 in (1,2)),price,F(w,1000),i<16,
                     (i%4,w),1,55,0,0,'B',29))
    rows=c.book(t,'low',1,'outer')[:100]
    # Third-product high bid is compatible only through .2825 guarded.
    for r in rows:
        if r['id']==21:r['filters']=dict(float_max=.283)
    return items,rows,wear

def run():
    lots,rows,w=generate()
    front=make_front(rows)
    exact=wc.audit(front,None,lambda:lots,5)
    fallback=wc.audit(front,None,lambda:lots,0)
    assert exact['mode']=='all_guarded_bands'
    totals={};minima={}
    for held in (8,9):
        count=0
        for old in combinations(range(16),held):
            g0=sum(lots[i].family==0 for i in old)
            cost0=sum(lots[i].cost for i in old)
            y0=sum(w[i] for i in old)
            for new in combinations(range(16,24),10-held):
                g=g0+sum(lots[i].family==0 for i in new)
                y=y0+sum(w[i] for i in new)
                if not 1<=g<=9 or not (3010<=y and y*182624<94875*10000):continue
                count+=1
                cost=cost0+sum(lots[i].cost for i in new)
                # .01 + .69 * (y/10000) < .283 - .0005
                k=(g,69*y<272500)
                minima[k]=min(cost,minima.get(k,cost))
        totals[str(held)+'+'+str(10-held)]=count
    # Complete the hidden tail with accounts at the last visible price,
    # the most favorable allowable completion. This is a test oracle only.
    cases=[]
    for (g,fit),cost in minima.items():
        vals=[[r['price'] for r in rows if r['name']==name and (r['id']!=21 or fit)] for name in t.w.NAMES]
        ranks=[(v+[22000]*5)[2:5] for v in vals]
        cases.append((g,cost,ranks))
    for sale,field in [(2,'with_app'),(6,'no_app')]:
        for stress in (False,True):
            for j in range(3):
                def net(case):
                    g,cost,ranks=case
                    mean=sum(F(n*r[j],20000) for n,r in zip([g,g,10-g,10-g],ranks))
                    sale_net=(mean*F(100-sale,100)*F(985,1000)*F(99,100)-F(99,100))*F(99,100)
                    spend=(F(cost,1000)*F(1039,1000)+F(35,100))*(1+F(7,3650))
                    return sale_net-spend*(F(101,100) if stress else 1)
                true=max(map(net,cases))
                col='stress_upper234' if stress else 'base_upper234'
                q=F(str(exact[field][col][j]))
                assert true<=q<true+F(1,10**6)
                assert F(str(fallback[field][col][j]))>=true
    return dict(synthetic_only=True,valid_combinations=totals,checked_classes=len(cases),
                exact_rounded_up_comparisons=12,relaxed_safe_comparisons=12,exact=exact,fallback=fallback)
if __name__=='__main__':print(json.dumps(run(),indent=2))
