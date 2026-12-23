"""Rank diversification, count actual capacity and construct one-slot price alerts."""
from capacity import *
def riskplan(p):
    if p.get('safe') is None:p['safe']=min(p['combined'],p['r3'],p['any1'])
    return p
def budget_rules(p,goal=0):
    # Maximum total in USD mills for a strictly positive floor or >= goal mills.
    A=[round(o['p']*1800)*936341 for o in p['out']]
    g=[x*o['q'][1]for x,o in zip(A,p['out'])]
    h=[x*(o['q']+[0,0,0])[2]for x,o in zip(A,p['out'])]
    mi=min((sum(h)*392),(4*sum(g)-max(g))*94)
    return (mi-goal*392*1800*1000000-int(not goal))//(392*1800*1030000)
def alerts(p,a):
    if not p:return []
    ten=[a[i]for i in p['ids']];total=sum(x.price for x in ten)
    cap=budget_rules(p);goal=budget_rules(p,10)
    result=[]
    for x in ten:
        remain=sum(y.w for y in ten if y!=x)
        # Inward margin handles numerical display and any finer lattice in future data.
        lo=max(0,math.ceil((p['cell'][0]-float(remain)+1e-10)*1e6))
        hi=min(1000000,math.floor((p['cell'][1]-float(remain)-1e-10)*1e6))
        if hi<=lo or cap-total+x.price<1:continue
        cost=total-x.price
        _,_,l,h=I[unpack(x.full)[0]]
        minimum=(l+(h-l)*F(lo,1000000))/100;maximum=(l+(h-l)*F(hi,1000000))/100
        result.append(dict(id=x.asset,n=x.full,c=x.col[4:-11],w=x.raw,lo=lo,hi=hi,price=x.price,max=cap-cost,goal=goal-cost,rawlo=math.ceil(minimum*10**6),rawhi=math.floor(maximum*10**6)))
    return sorted(result,key=lambda d:-d['price'])
def diagnose(a,b,timer=24):
    start=time.monotonic()
    ps,m=surface(a,b,limit_time=start+timer)
    full=ps;info=m
    if not m['finished']:
        full,info=surface(a,b,stress=True,limit_time=time.monotonic()+6)
        ps=ps+full
    robust=[v for v in full if v['safe']>1e-9]
    balanced=[v for v in robust if v['peak_fraction']<=.5+1e-12]
    witness=best(robust,'safe')
    mix=best(balanced,'safe')
    n=len({p['label']for p in ps});n2=len({p['label']for p in robust})
    capacity_test=None
    if info['finished'] and 0<len(robust)<=60 and max(x['cost']for x in robust)<.40 and len(a)<=4500:
        capacity_test=capacity(robust,a)
    rare=best(ps,'safe',.5)
    rules=alerts(rare,a)
    return dict(n=n,n2=n2,n3=len({p['label'] for p in balanced}),method=selected(ps),choice=mix or witness,
        alerts=rules,meta=m,stress=info,capacity=capacity_test,
        minshare=min((v['peak_fraction'] for v in robust),default=None))
def compare(prev,cur):
    if not prev:return
    now=cur['active'];before=prev['active']
    cur['drop']=sum(x.price>now[i].price for i,x in before.items() if i in now)
    cur['lost']=len(set(before)-set(now))
    cur['won']=len(set(now)-set(before))
    cur['rescued']=None
    p=prev['study']['method'].get('balanced')
    if not p:return
    seen=set(p['ids'])
    q=Quotes(cur['s']['books'],1,False)
    for r in prev['study']['alerts']:
        ids=seen-{r['id']}
        if not ids<=now.keys():continue
        for i,x in now.items():
            if i in ids or x.col[4:-11]!=r['c'] or x.price>r['max'] or not r['lo']<=x.w*1000000<=r['hi']:continue
            if i in before and before[i].price<=x.price:continue
            ns=[now[k] for k in sorted(ids)]+[x]
            y=evaluate(ns,q)
            if not y:continue
            u=riskplan(liquidity(ns,q))
            if u['safe']>1e-9 and u['peak_fraction']<=.5+1e-12 and (not cur['rescued'] or cur['rescued']['safe']<u['safe']):
                cur['rescued']=u
