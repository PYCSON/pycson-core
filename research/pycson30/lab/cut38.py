from public38 import *
from reverse38 import *
def limit(g):
    key='pulse_ind0_'+g
    d=get('portfolio_'+key)
    q=public(get('pulse')['top'])
    y=get('lp_'+key)
    old=get('eval38_pulse_'+g)['one']
    used=list(old['p']['d']);assert len(used)==10
    pool=material(get('W_'+key)['d'])
    def none(pool,ex):return solve([x for i,x in pool.items()if i not in ex],q,up=UP,down=math.floor((1-R)*1000000),positive=True,guard=500,nodes=200000,regional_limit=50000)
    bound=old['ub']+float(FIX)
    remove=sorted(used,key=lambda i:-y.get(i,0))
    for i in remove:
        if none(pool,[i])['upper_usd']==0:remove=[i];break
    if len(remove)>1:
        for i in remove[:]:
            trial=[j for j in remove if j!=i]
            if none(pool,trial)['upper_usd']==0:remove=trial
    raw={x.asset:x for x in fetch(g,'pulse')if safe(x)}
    r=none(raw,remove);r.pop('missing_quotes')
    assert r['status']=='NO_POSITIVE_PRICED'
    ub=min(d['upper'],bound*len(remove))
    print(g,len(raw),len(remove),bound,ub,flush=True)
    dump('capacity38_'+g,dict(ub=ub,each=bound,remove=remove,r=r))
if __name__=='__main__':
    with ProcessPoolExecutor(max_workers=2)as workers:list(workers.map(limit,['Res_Normal','Ind_Normal','Con_Normal']))
