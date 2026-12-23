"""Capacity experiment on new panels. Try modest deterioration before the 2% shock."""
from certify38 import *
from dual38 import fit
from econ38 import safe
def volume(arg):
    s,g,cut=arg
    key=s+'_ind'+str(cut)+'_'+g
    q=public(get(s)['top']);q2=public({k:v*SCALE for k,v in get(s)['top'].items()})
    a=[x for x in fetch(g,s)if safe(x)]
    net=QFX*(1-cut/10000);down=math.floor((1-net)*1e6)
    assert 1-down/1e6>=net
    W=[]
    solve(a,q,up=UP,down=down,guard=500,positive=True,windows=W)
    pool={x.asset:x for lo,hi,b,ls in W for x,v in ls}
    print(key,len(a),len(W),len(pool),sum(len(t[3])for t in W),flush=True)
    dump('W_'+key,dict(d={i:[x.price,x.full,x.raw]for i,x in pool.items()},w=[[str(l),str(h),b,[[x.asset,v]for x,v in seq]]for l,h,b,seq in W]))
    if W:fit(key)
    else:dump('lp_'+key,{})
    y=get('lp_'+key)
    c={i:math.ceil(v*1000*SCALE/(1+UP/1e6))for i,v in y.items()}
    z=[replace(x,price=x.price*SCALE+c.get(x.asset,0)+1)for x in a]
    r=solve(z,q2,up=UP,down=down,guard=500,positive=True,nodes=200000,regional_limit=90000)
    r.pop('missing_quotes')
    ub=(sum(c.values())+len(a))*(10**6+UP)/(10**9*SCALE)
    assert r['status']=='NO_POSITIVE_PRICED' and r['upper_usd']==0
    seen=set();seq=[]
    for j in range(60):
        if len(pool)<10:break
        p=solve(list(pool.values()),q,up=UP,down=down,guard=500,positive=True,nodes=100000,regional_limit=30000)
        if not p['best']:break
        ten=[pool.pop(x['asset'])for x in p['best']['inputs']]
        u=calc(ten,q);ask=sum(x.price for x in ten)/1000;gross=sum(o['q'][0]*o['p']/1000 for o in u['out'])
        names=set(o['n'] for o in u['out']);val=gross*net-ask*COST
        if val<=0:break
        seq.append(dict(ids=u['ids'],label=u['label'],out=u['out'],ask=ask,gross=gross,z=val,repeated=len(names&seen),ub=p['upper_usd'],status=p['status']))
        seen|=names
    greedy=sum(x['z']for x in seq)
    assert greedy<=ub+1e-8
    print(key,'signatures',len(seq),greedy,ub,flush=True)
    dump('portfolio_'+key,dict(result=r,extra=c,scale=SCALE,up=UP,down=down,upper=ub,seq=seq,greedy=greedy))
if __name__=='__main__':
    groups=['Mil_Normal','Res_Normal','Ind_Normal','Con_Normal']
    with ProcessPoolExecutor(max_workers=2)as p:list(p.map(volume,[(s,g,c)for s in sys.argv[1:] for c in (0,200) for g in groups]))
