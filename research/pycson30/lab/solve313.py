"""Third-rung analysis, 4 covered collections. Rank is per order, not per unit.
All costs here are scenarios. Never read an account, offer or trade identifier.
The interval dual is an upper bound even when no discrete solution is found.
"""
from stress312 import *
from scipy.optimize import milp,Bounds,LinearConstraint
import numpy as np
from itertools import combinations
from track312 import meta
from decimal import Decimal
from functools import lru_cache
from statistics import median
from pathlib import Path
TUP=('W','M')
def pricebook(code,rank):
    now=get('pair312'+code)['top']
    if not rank:return now
    return {n:min(b[rank-1],now[n])for n,b in get('earlier312')['top'].items() if len(b)>=rank and n in now}
def charge(spend,extra=0):
    return float(A)*sum(spend.values())+float(FIX)+(len(spend)-1)*EXTRA_FIXED+COST_MIN*sum(max(0,5-x*1.03)for x in spend.values())+extra
def net(a,book):
    ten=[t for t,m in a];paid=Counter()
    for x,m in a:paid[m]+=x.price/1000
    z=evaluate(ten,book)
    if not z:return
    p=report(ten,book);cost=charge(paid)
    return dict(ask=p['ask'],gross=p['gross'],net=p['gross']*float(R)*.98-cost,peak=p['peak'],label=p['label'],
        spent=dict(paid),risk=sum(x['p']for x in p['out']if x['q'][0]/1000*float(R)*.98<cost),
        inputs=[[x.full,x.raw,x.price,m]for x,m in a],outputs=[[o['n'],o['p'],o['q'][0]]for o in p['out']])
def solve(pool,book,venues,cap=6,cut=-.5,exclude=False):
    # Each asset contributes its cheapest quote within the selected set. If it
    # actually uses fewer venues the proper subset is examined separately.
    cols=set()
    by=defaultdict(list)
    for t,quotes in pool:
        if exclude=='only' and t.full.startswith(FAL):continue
        if exclude==True and (t.col in (ARAB,CORE)or not safe(t,'away')):continue
        q=[(p,v)for v,p in quotes.items()if v in venues and p]
        if q:
            p,m=min(q);by[t.col].append((replace(t,price=p),m));cols.add(t.col)
    fixed=float(FIX)+(len(venues)-1)*EXTRA_FIXED
    best=None;ceiling=-1e9;solves=0
    for lo,hi,rates in windows('Cla',False,book,cols):
        options=[];ix=[]
        for c,(gain,floor) in rates.items():
            if floor*9506*98<12000*10000*100 or not by[c]:continue
            start=len(options)
            options.extend((float(gain/1800000*float(R)*.98-x.price/1000*float(A)),x,m)for x,m in by[c])
            ix.append(np.arange(start,len(options)))
        if sum(min(cap,len(j)) for j in ix)<10:continue
        v=np.array([x[0]for x in options]);w=np.array([float(x[1].w)for x in options])
        limit=np.full(len(v),np.inf);lb=-2000;hb=2000;ub=1e9
        for k in range(36):
            lam=(lb+hb)/2;adjust=v-lam*w
            ids=np.concatenate([j[np.argpartition(-adjust[j],min(cap-1,len(j)-1))[:cap]]for j in ix])
            win=ids[np.argsort(-adjust[ids])[:10]]
            score=adjust[win].sum()+max(lam*float(hi),lam*float(lo))-fixed;ub=min(ub,score)
            if ub<cut:break
            # Forced entry displaces a unit of its own group if saturated.
            margin=np.full(len(v),min(adjust[win]))
            for j in ix:
                winners=win[(win>=j[0])&(win<=j[-1])]
                if len(winners)==cap:margin[j]=min(adjust[winners])
            limit=np.minimum(limit,score+np.minimum(0,adjust-margin))
            if w[win].sum()>float(hi):lb=lam
            elif w[win].sum()<float(lo):hb=lam
            else:break
        if ub<cut:ceiling=max(ceiling,ub);continue
        ids=np.where(limit>=cut-1.e-5)[0]
        if len(ids)<10:ceiling=max(ceiling,cut);continue
        a=[options[j]for j in ids]
        mat=[np.ones(len(a)),w[ids]]+[[int(x.col==c)for u,x,m in a]for c in sorted(cols)]
        bottom=[10,float(lo)-1e-8]+[0]*len(cols);upper=[10,float(hi)+1e-8]+[cap]*len(cols)
        solves+=1
        z=milp(-v[ids],integrality=1,bounds=Bounds(0,1),constraints=LinearConstraint(mat,bottom,upper),options=dict(time_limit=8,mip_rel_gap=0))
        if z.status==2:ceiling=max(ceiling,cut);continue
        if z.status!=0:ceiling=max(ceiling,ub);continue
        ceiling=max(ceiling,cut,-z.mip_dual_bound-fixed)
        ten=[(x,m)for (u,x,m),flag in zip(a,z.x)if flag>.5]
        candidate=net(ten,book)
        if candidate and set(candidate['spent'])==set(venues) and (best is None or candidate['net']>best['net']):best=candidate
    return dict(ub=float(ceiling),best=best,solves=solves)
def pool313(code,cols,add=None):
    pool=[];fingerprints=set()
    for i,n,w,p,q,r in src312(code,G):
        if I[unpack(n)[0]][1]not in cols or not (p or q and r>=90):continue
        x=item('manual',str(i),str(i),n,w,p or q);fingerprints.add((n,round(float(w),7)))
        pool.append((x,dict(W=p,M=q if r>=90 else 0)))
    def push(n,w,p,m):
        k=str(100000000+len(pool))
        if (n,round(float(w),7))in fingerprints:return
        x=item('manual',k,k,n,w,p);pool.append((x,{m:p}));fingerprints.add((n,round(float(w),7)))
    if add=='hold':
        for n,w,p,m in anchor():
            if n.startswith(FAL):push(n,w,p,m)
    if add=='store':
        for n,(p,w)in get('venue313')['store'].items():
            if w and I[unpack(n)[0]][1]in cols and not unpack(n)[1]and I[unpack(n)[0]][0]=='Cla':
                try:push(n,w,p,'S')
                except (AssertionError,ValueError):pass
    return pool
def anchor():
    z=get('depth312C')['2']['B90-all'];take=dict(zip(z['ids'],z['src']))
    return sorted([[n,w,p if take[i]=='W'else q,take[i]] for i,n,w,p,q,r in src312('C',G)if i in take])
def run(job):
    c,rank,add,cap,ex,cut=job
    book=public(pricebook(c,rank));cols={col for (t,col),outs in O.items()if t=='Cla' and all(any(name(n,b)in book for b in BANDS) for n,l,h in outs)}
    pool=pool313(c,cols,add)
    opt='WMS' if add=='store'else 'WM';test={}
    for i in range(1,len(opt)+1):
        for vs in combinations(opt,i):
            if add=='store'and 'S' not in vs:continue
            test[''.join(vs)]=solve(pool,book,vs,cap,cut,ex)
    best=max((z['best']for z in test.values()if z['best']),key=lambda x:x['net'],default=None)
    key=c+str(rank)+str(add)+str(cap)+('noF' if ex=='only' else 'z' if ex else '')
    data=dict(upper=max(z['ub']for z in test.values()),best=best,solves=sum(z['solves']for z in test.values()),singles=sum('S'in q for x,q in pool))
    print(key,round(data['upper'],5),best and (round(best['net'],5),best['label'],best['spent']),data['singles'],flush=True)
    return key,data
if __name__=='__main__':
    jobs=[('C',3,None,6,False,-.6),('D',3,None,6,False,-3.1),('D',3,'hold',6,False,-.6),('D',3,'store',6,False,-1),('C',3,'store',6,False,-.6),
          ('C',3,None,10,False,-.4),('D',3,None,10,False,-.4),('D',3,None,6,'only',-7.45),('C',3,None,6,'only',-7.45),('D',3,None,6,True,-7.45),('D',3,'store',6,True,-6),('C',3,None,6,True,-7.45),('D',2,None,6,False,-1.2),('D',2,'hold',6,False,3.)]
    with ProcessPoolExecutor(max_workers=3)as pool:dump('solve313',dict(pool.map(run,jobs)))
