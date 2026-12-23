"""Unlimited parallel contracts, each input used once. Independent check on the full material universe."""
from batch38 import *
from dataclasses import replace
SCALE=10**6
UP=math.floor((COST-1)*10**6)
DOWN=math.floor((1-QFX*.98)*10**6)
assert (1+UP/1e6)<=COST and (1-DOWN/1e6)>=QFX*.98
def prove(s):
    pen=get('lp_'+s)
    charge={i:math.ceil(v*1000*SCALE/(1+UP/1e6)) for i,v in pen.items()}
    pool=[];total=0
    for x in fetch('Mil_Normal',s):
        if not independent(x):continue
        u=charge.get(x.asset,0)+1
        assert u>=0
        total+=u
        pool.append(replace(x,price=x.price*SCALE+u))
    q=public({k:v*SCALE for k,v in get(s)['top'].items()})
    r=solve(pool,q,up=UP,down=DOWN,guard=500,positive=True,nodes=300000,regional_limit=90000)
    r.pop('missing_quotes')
    assert r['status']=='NO_POSITIVE_PRICED' and r['upper_usd']==0, (s,r['status'],r['upper_usd'])
    ub=total*(10**6+UP)/(10**9*SCALE)
    for g in get(s)['live']:
        if g=='Mil_Normal':continue
        if g in plans(s):
            z=get('stress_'+s+'_'+g)
            assert z[1]['ub']==0 and (z[1]['status']=='NO_POSITIVE_PRICED' or (z[1]['status']=='MONOTONE' and z[0]['ub']==0))
        else:
            z=get(('net_' if s=='market' else 'old_')+g)['2'] if s in ('market','replay_market') else get('step_'+s+'_'+g)
            assert z['upper_usd']<=0
    print(s,len(pool),len(pen),ub,ub-FULLFIX,r['nodes'],flush=True)
    assert sum(v['z'] for v in get('greedy_'+s))<=ub+1e-9
    dump('proof_'+s,dict(result=r,extra=charge,scale=SCALE,sum_ticks=total,up=UP,down=DOWN,upper=ub,net_upper=ub-FULLFIX))
if __name__=='__main__':
    with ProcessPoolExecutor(max_workers=2) as workers:list(workers.map(prove,reversed(STEMS)))
