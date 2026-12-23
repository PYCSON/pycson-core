"""Maximize tolerable proportional loss on the largest output, with outward-rounded certificates."""
from shock import *
def liquidity(t,q,guard=500):
    # Model otherwise missing later quotes at zero and track their exposure separately.
    p=calc(t,q);xx=p['out']
    v=lambda j,o: (o['q']+[0]*6)[j]*.001*NET
    expected=sum(v(1,o)*o['p']for o in xx)
    loss=max(v(1,o)*o['p']for o in xx)
    hit=max(xx,key=lambda o:v(1,o)*o['p'])
    techit=sum(v(1,o)*o['p']for o in xx if isT(o['n']))
    vec=[expected-loss*.25,p['r3']+p['cost'],expected*94/98,p['any1']+p['cost']]
    limit=min(vec)
    p.update(peak=loss,primary=hit['n'],peak_fraction=loss/expected if expected else 0,
        shock25=expected-p['cost']-.25*loss,techit=techit,tec0=p['ev']-techit,
        withstand=p['ev']/loss if loss else None,gap3=sum(o['p']for o in xx if len(o['q'])<3),
        limit=limit/1.03,headroom=(limit-p['cost'])/1.03,combined=expected*94/98-.25*loss*94/98-p['cost'],
        limit_reason=['最大产物降价 25%','全部退至第三笔','卖费 6%','最不利额外撤单'][vec.index(limit)],guard=guard)
    return p
def levels_for(a,b,guard=500,rank=1):
 q=Quotes(b,rank,False);wins=[]
 solve(list(a.values()),q,guard=guard,positive=True,windows=wins,down=63659)
 return q,[compile_region(a,q,l,h,[x.asset for x,z in c],936341) for l,h,u,c in wins]
def strongest(q,sets,bps,budget=125):
    best=ub=0;winner=None
    for pack in sets:
        if not pack:continue
        x,c,w,g,p,d,l,h,t=pack
        new=x,c,w,[v*100 for v in g],p,d,l,h,t
        v,ten,ceil,num=optimize(new,bps,best,budget)
        ub=max(ub,ceil)
        if v>best:
            best=v;winner=liquidity(ten,q)
            assert abs(winner['ev']-winner['peak']*bps/10000-v/(100*UNIT))<1e-8
    return dict(value=best/(100*UNIT),upper=ub/(100*UNIT),plan=winner)
def threshold(a,b):
    q,sets=levels_for(a,b)
    l,h=0,10000;points={}
    while l<h:
        mid=(l+h+1)//2
        z=strongest(q,sets,mid,300)
        points[str(mid)]=z
        if z['value']>0:l=mid
        elif z['upper']==0:h=mid-1
        else:raise ValueError(('gap',mid,z['upper']))
    return dict(bps=l,steps=points)
