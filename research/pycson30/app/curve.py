from exposure import *
from copy import deepcopy
def curve(a,b,rate=936341,guard=500,allow_dollar=0.0):
    # Find the exact upper envelope of a set of linear recipe EVs.
    # A recipe that wins at both endpoints wins throughout by linearity.
    name='Tec-9 | VariCamo (Factory New)'
    r=Quotes(b,1,False)[name]
    assert all(not x['filters'] for x in r) and len(r)>=2
    start=r[1]['price'];points={}
    def query(price):
        if price in points:return points[price]
        t=deepcopy(b)
        for row in t[name]['orders']+t[name]['unknown_quotes']:row['price']=min(price,row['price'])
        q=Quotes(t,1,False)
        z=solve(list(a.values()),q,guard=guard,down=1000000-rate,nodes=120000)
        if z['status']!='OPTIMAL_PRICED':raise ValueError('not certified')
        ten=[a[i['asset']]for i in z['best']['inputs']]
        u=calc(ten,q)
        f=sum(o['p']for o in u['out']if o['n']==name)
        vals=(z['best']['ev_ticks'],u['label'],round(f*1800),u['ids'])
        points[price]=vals
        return vals
    def rec(l,h):
        x=query(l);y=query(h)
        if l==h or x[2]==y[2]:
            assert x[0]+x[2]*(h-l)*rate==y[0]
            return [dict(low=l,high=h,left=x[0]/Y,right=y[0]/Y,label=x[1],p=x[2]/1800,ids=x[3])]
        m=(l+h)//2
        return rec(l,m)+rec(m+1,h)
    seg=[]
    for row in rec(0,start):
        if seg and row['p']==seg[-1]['p']:
            seg[-1].update(high=row['high'],right=row['right'])
        else:seg.append(row)
    for row in seg:
        if row['right']>0:
            line=row['low']
            if row['left']<=0:line+=math.floor(-row['left']*1e9/(row['p']*rate))+1
            assert query(line)[0]>0 and (line==0 or query(line-1)[0]<=0)
            return dict(threshold=line,segments=seg,points=len(points))
    return dict(threshold=None,segments=seg,points=len(points))
