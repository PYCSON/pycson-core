from bulk37 import *
from concurrent.futures import ProcessPoolExecutor
def public(top):
    return Quotes({n:dict(orders=[dict(price=p,remaining=1,filters=None)],unknown_quotes=[]) for n,p in top.items()},0,False)
def optimum(a,top,up=30000,down=63659,nodes=15000):
    def run(block):
        z=solve(list(block),public(top),up=up,down=down,guard=500,nodes=nodes,regional_limit=3000)
        v=z.pop('best')
        z.pop('missing_quotes')
        if v:
            ten=[a[u['asset']]for u in v['inputs']];ids=[x.asset for x in ten]
            plan=calc(ten,public(top))
            net=sum(x['p']*x['q'][0]/1000 for x in plan['out'])
            cost=sum(x.price for x in ten)/1000
            assert abs(net*(1-down/1e6)-cost*(1+up/1e6)-v['ev_usd'])<1e-7
            z.update(p=dict(ids=ids,label=plan['label'],out=plan['out'],ev=v['ev_usd'],input=cost,gross=net,
              peak=max(x['p']*x['q'][0]/1000 for x in plan['out'])/net,margin=plan['margin'],loss=sum(x['p']for x in plan['out'] if x['q'][0]/1000*(1-down/1e6)<cost*(1+up/1e6))))
        return z
    return run(a.values()) if len(a)>=10 else {'status':'INSUFFICIENT'}
def onetier(g):
    t=time.monotonic();top=get('market')['top']
    a={x.asset:x for x in fetch(g) if independent(x)}
    z=dict(raw=len(a),series=len(set(x.col for x in a.values())),names=len(set(x.full for x in a.values())))
    def f(k,x,**kw):
        r=optimum(x,top,**kw);z[k]=r;p=r.get('p',{})
        print(g,k,len(x),r['status'],r.get('upper_usd'),round(p.get('ev',-999),6),p.get('label'),round(time.monotonic()-t,2),flush=True)
        dump('m_'+g,z)
    f('full',a)
    if not z['full'].get('p'):return
    f('app',a,down=20000)
    if z['full']['p']['ev']>0:
        f('strict',a,down=101877)
        exclude=set()
        for j in range(2):
            p=z['full' if not j else 'next1'].get('p')
            if not p or p['ev']<=0:break
            exclude.update(p['ids'])
            f('next'+str(j+1),{i:x for i,x in a.items()if i not in exclude})
    f('thin',byname(a,1))
    f('fifty',byname(a,50))
def byname(a,n):
    u=defaultdict(list)
    for x in a.values():u[x.full].append(x)
    return {x.asset:x for v in u.values()for x in nsmallest(n,v,key=lambda x:(x.price,int(x.asset)))}
if __name__=='__main__':
    with ProcessPoolExecutor(max_workers=3)as pool:list(pool.map(onetier,sorted(get('market')['live'],key=lambda k:('Con' not in k and 'Mil' not in k,k))))
