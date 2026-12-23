from follow38 import *
from concurrent.futures import ProcessPoolExecutor
CARRY=1+.05*14/365
FULLFIX=.35*CARRY+.99
QFX=NET*.99
COST=1.07017*CARRY
def scan(arg):
    stem,g=arg
    path=LAB/('keep_'+stem+'_'+g+'.gz')
    if path.exists():pool=list(material(load(path)['d']).values())
    else:pool=[x for x in fetch(g,stem) if independent(x)]
    top=public(get(stem)['top']);out=[]
    for cut in [0,.02]:
        if cut and not out[0]['ub']:out.append(dict(ub=0,lb=0,status='MONOTONE'));break
        q=QFX*(1-cut)
        r=solve(pool,top,up=math.floor((COST-1)*1e6),down=math.floor((1-q)*1e6),positive=True,guard=500,nodes=50000,regional_limit=18000)
        p=r['best'];z=dict(ub=r['upper_usd'] or 0,lb=0,status=r['status'])
        if p:
            cost=sum(x['buyer_usd']for x in p['inputs'])
            prop=math.floor((1-q)*1e6)
            gross=(p['ev_usd']+p['total_cost_usd'])/(1-prop/1e6)
            z.update(lb=max(0,gross*q-cost*COST),ask=cost,gross=gross,ids=[x['asset']for x in p['inputs']])
        out.append(z)
    print(stem,g,[(round(x['lb'],5),round(x['ub'],5))for x in out],flush=True)
    dump('stress_'+stem+'_'+g,out)
if __name__=='__main__':
    with ProcessPoolExecutor(max_workers=2)as p:list(p.map(scan,[(k,g)for k in sys.argv[1:]for g in plans(k)]))
