"""PYCSON 2.7. Read-only. All dollar costs include 3% input buffer."""
from frames import *
from itertools import product,combinations
from dataclasses import replace
NET=.936341
class Book(dict):
    def __init__(self,books,rank=1,cap=None,plain=False):
        super().__init__()
        self.rank=rank
        for n,b in books.items():
            # Public max is only a consistency alarm. A stale price is never raised.
            rows=[o for o in b['unknown_quotes']+b['orders'] if o['remaining']>0 and not (plain and o['filters'])]
            self[n]=sorted(rows,key=lambda o:-o['price'])
            if cap is not None and max((o['price'] for o in rows if not o['filters']),default=0)>cap.get(n,0):
                self[n]=[]
    def fits(self,n,v):
        return [a for a in self.get(n,[]) if not a['filters'] or F(str(a['filters'].get('float_min',0)))+F(1,1000000)<v/100<F(str(a['filters'].get('float_max',1)))-F(1,1000000)]
    def quote(self,n,v):
        a=self.fits(n,v)
        return a[self.rank]['price'] if len(a)>self.rank else None
def evaluate(ten,q,guard=500):
    require(len(ten)==len(set(x.asset for x in ten))==10 and len(set((x.tier,x.st) for x in ten))==1,'invalid inputs')
    a=sum(x.w for x in ten)/10
    v0=ten[0];cost=sum(x.price for x in ten)*.00103
    ys=[];margin=1
    for c,k in sorted(Counter(x.col for x in ten).items()):
        for n,v in outputs(v0.tier,c,v0.st,a):
            margin=min(margin,min(abs(v-b) for b in CUT)/100)
            if margin<=F(guard,10**6):return None
            z=q.fits(n,v)
            if len(z)<=q.rank:return None
            p=k/(10*len(O[v0.tier,c]))
            ys.append(dict(name=n,wear=float(v/100),p=p,ladder=[[o['price'],o['remaining']] for o in z]))
    assert abs(sum(y['p'] for y in ys)-1)<1e-9
    def ev(j):
        if all(len(y['ladder'])>j for y in ys):
            return sum(y['p']*y['ladder'][j][0]*.001*NET for y in ys)-cost
    r=q.rank
    net=[(y['p'],y['ladder'][r][0]*.001*NET-cost) for y in ys]
    return dict(ids=sorted(x.asset for x in ten),cols=dict(Counter(x.col for x in ten)),cost=cost,rank=r,ev=ev(r),first=ev(0),second=ev(1),third=ev(2),
                fee6=(ev(r)+cost)*94/98-cost,win=sum(p for p,b in net if b>0),low=min(b for p,b in net),high=max(b for p,b in net),margin=float(margin),out=ys)
def single(rows,q,guard=500,nodes=45000,fee6=False,positive=True,penalty=None):
    if len(rows)<10:return None,'INSUFFICIENT'
    pool=[replace(x,price=x.price+penalty.get(x.asset,0)) for x in rows] if penalty else rows
    ans=solve(pool,q,down=101877 if fee6 else 63659,guard=guard,positive=positive,nodes=nodes,regional_limit=nodes)
    if not ans['best']:return None,ans['status']
    by={x.asset:x for x in rows}
    a=evaluate([by[o['asset']] for o in ans['best']['inputs']],q,guard)
    if not penalty:require(abs(a['fee6' if fee6 else 'ev']-ans['best']['ev_usd'])<1e-7,'pricing mismatch')
    return a,ans['status']
def levels(plans,rank,unit=False):
    L={}
    for a in plans:
        for y in a['out']:
            n=y['name'];ladder=y['ladder']
            # Do not reuse two incompatible wear-specific ladders.
            if n in L and L[n]!=ladder:return None
            L[n]=ladder
    return {n:[v for v,k in ladder[rank:] for _ in range(1 if unit else min(k,len(plans)))] for n,ladder in L.items()}
def batch(plans,rank=1,full=False,unit=False):
    ids=[i for x in plans for i in x['ids']]
    require(len(set(ids))==len(ids)==10*len(plans),'overlapping inputs')
    ladders=levels(plans,rank,unit)
    if ladders is None:return None
    total=sum(x['cost'] for x in plans);raw=0;noimpact=0
    for n,l in ladders.items():
        prob=[1.]
        for a in plans:
            p=sum(y['p'] for y in a['out'] if y['name']==n)
            if not p:continue
            prob=[x*(1-p)+y*p for x,y in zip(prob+[0],[0]+prob)]
        if len(l)<len(prob)-1:return None
        raw+=sum(p*sum(l[:k]) for k,p in enumerate(prob))
        noimpact+=sum(p*k*l[0] for k,p in enumerate(prob))
    v=dict(count=len(plans),cost=total,ev=raw*.001*NET-total,naive=noimpact*.001*NET-total,impact=(noimpact-raw)*.001*NET,fee6=raw*.000898123-total)
    if full:
        # State includes the draw for every contract, preserving within-contract exclusivity.
        pnl=[]
        for state in product(*(a['out'] for a in plans)):
            c=Counter(z['name'] for z in state)
            pnl.append((sum(sum(ladders[n][:k]) for n,k in c.items())*.001*NET-total, math.prod(z['p'] for z in state)))
        require(abs(sum(b*p for b,p in pnl)-v['ev'])<1e-7,'joint EV mismatch')
        v.update(win=sum(p for b,p in pnl if b>0),low=min(b for b,p in pnl),high=max(b for b,p in pnl))
    return v
def greedy(rows,q,maxn=4):
    plans=[];status=[]
    for i in range(maxn):
        a,s=single(rows,q)
        status.append(s)
        if not a:break
        plans.append(a)
        rows=[x for x in rows if x.asset not in a['ids']]
    return plans,status
