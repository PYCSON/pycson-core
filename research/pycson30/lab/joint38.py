from batch38 import *
def stage(s):
    g='Mil_Normal';q=public(get(s)['top'])
    a=[x for x in fetch(g,s)if independent(x)]
    up=math.floor((COST-1)*1e6);down=math.floor((1-QFX*.98)*1e6)
    W=[]
    solve(a,q,up=up,down=down,guard=500,positive=True,windows=W)
    pool={x.asset:x for lo,hi,b,ls in W for x,v in ls}
    print(s,len(a),len(W),len(pool),sum(len(t[3])for t in W),flush=True)
    dump('W_'+s,dict(d={i:[x.price,x.full,x.raw]for i,x in pool.items()},w=[[str(l),str(h),b,[[x.asset,v]for x,v in seq]]for l,h,b,seq in W]))
    used=set();seen=set();r=[]
    for j in range(30):
        if len(pool)<10:break
        p=solve(list(pool.values()),q,up=up,down=down,guard=500,positive=True,nodes=60000,regional_limit=22000)
        if not p['best']:break
        t=[pool.pop(x['asset'])for x in p['best']['inputs']]
        a=calc(t,q);ask=sum(x.price for x in t)/1000;gross=sum(o['q'][0]*o['p']/1000 for o in a['out'])
        names=set(o['n']for o in a['out'])
        z=gross*QFX*.98-ask*COST
        r.append(dict(ids=a['ids'],label=a['label'],ask=ask,gross=gross,z=z,repeated=len(names&seen),ub=p['upper_usd'],status=p['status']))
        seen|=names
    print('greedy',s,len(r),[round(k['z'],4) for k in r],sum(k['z']for k in r)-FULLFIX,flush=True)
    dump('greedy_'+s,r)
if __name__=='__main__':
    with ProcessPoolExecutor(max_workers=2)as p:list(p.map(stage,reversed(STEMS)))
