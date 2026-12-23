"""Generate aggregate tables for one local observation. No item or order identifiers."""
from cycle381 import *
from static381 import static, discover
import json,sys

def summary(data,cert=None):
    s,a=session(data)[-1]
    if data['mode']!='Cla_Normal':raise ValueError('ordinary Classified only')
    b=s['books'];q=Quotes(b,1,False)
    all_pool={i:x for i,x in a.items()if safe(x,'all')}
    charges=cert if cert is not None else discover(all_pool,q)['prices']
    limits=static(all_pool,q,charges)
    out={'bounds':limits,'cases':{}}
    for key in ('one','all'):
        p={i:x for i,x in a.items()if safe(x,key)}
        v,status=choose(p,q)
        if status!='OPTIMAL_PRICED':raise ValueError('uncertain first choice')
        log=second_paths(p,b,limits['k1'])
        for z in log:
            if z['state']=='?':raise ValueError('budget-constrained search needed')
        eligible=sum(z['prob'] for z in log if z['state']=='funded')
        g=game(v)
        gain=g.margin+sum(z['prob']*z['margin'] for z in log if z['state']=='funded')
        trial=settled(g.minimum/100,gain,1+eligible)
        stats=dict(eligible=eligible,adaptive=trial,margin=g.margin,
                   protected=ladder(p,b),unchanged=ladder(p,b,False),
                   fresh={},label=v['label'],ask=v['ask'])
        for kind,law in [('second',g),('shock',game(v,1,200)),('third',game(v,2))]:
            grid=[]
            for n in (2,3,4,5,6):
                a0=[]
                for rho in (0,.5,.7,.8,.9,.95,1):
                    r=optimum(law,n,rho)
                    a0.append([round(r[x],6) for x in ('net','k','mean','loss','median','p05')])
                grid.append(a0)
            stats['fresh'][kind]=dict(grid=grid,threshold=threshold(law,5))
        out['cases'][key]=stats
    return out

if __name__=='__main__':
    data=read(sys.argv[1])
    result=summary(data,read(sys.argv[2])['prices'] if len(sys.argv)>2 else None)
    print(json.dumps(result,ensure_ascii=False,indent=1))
