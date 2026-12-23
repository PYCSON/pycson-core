from engine import *
from itertools import combinations_with_replacement
def label(t):return ' + '.join(c[4:-11]+' ×'+str(k)for c,k in sorted(Counter(x.col for x in t).items()))
def isT(n):return n.removeprefix(PFX).startswith('Tec-9 |')
class Quotes(Book):
 def __init__(self,books,rank=1,zero=True,flex=False,universe=()):
    super().__init__(books,rank)
    self.zero=zero;self.flex=flex
    for n in universe:
        if flex or (isT(n) and zero):self.setdefault(n,[])
 def fits(self,n,v):
    if isT(n) and self.zero:return []
    return super().fits(n,v)
 def quote(self,n,v):
    y=super().quote(n,v)
    return 0 if y is None and (self.flex or (isT(n) and self.zero)) else y
def calc(t,b):
 assert len(t)==len(set(x.asset for x in t))==10 and len(set((x.tier,x.st) for x in t))==1
 m=sum(x.w for x in t)/10; cost=sum(x.price for x in t)*.00103
 r=t[0];values=[];margin=1
 for c,k in sorted(Counter(x.col for x in t).items()):
    for n,w in outputs(r.tier,c,r.st,m):
        margin=min(margin,min(abs(w-z)/100 for z in CUT))
        p=k/10/len(O[r.tier,c])
        prices=[o['price']for o in b.fits(n,w)]
        values.append(dict(n=n,w=float(w/100),p=p,q=prices[:6],mon=n in b,c=c))
 assert margin>F(5,10000) and abs(sum(a['p'] for a in values)-1)<1e-9
 def money(a,j=1):return (a['q']+[0]*6)[j]*.001*NET
 def amount(a,j=1):return a['p']*money(a,j)
 def net(j):return sum(amount(a,j) for a in values)-cost
 def loss(j):return [amount(a)-amount(a,j)for a in values]
 l1,l2,l3=map(loss,[2,3,4]);drop=max(sum(nlargest(3,l1)),max(l3),max(d+u for i,d in enumerate(l2) for j,u in enumerate(l1)if i!=j))
 return dict(cost=cost,ev=net(1),r1=net(0),r3=net(2),r4=net(3),fee6=(net(1)+cost)*94/98-cost,any1=net(1)-max(l1),any2=net(1)-max(sum(nlargest(2,l1)),max(l2)),any3=net(1)-drop,
    zero1=net(1)-max(map(amount,values)),missing=sum(a['p']for a in values if len(a['q'])<2),win=sum(a['p']for a in values if money(a)>cost),
    m=float(m),margin=float(margin),label=label(t),out=values,ids=[x.asset for x in t],tec=sum(a['p']for a in values if isT(a['n'])))
def find(rows,books,rank=1,zero=True,flex=False,down=63659,nodes=150000,**kwargs):
 if len(rows)<10:return None
 v=rows[0];names={name((PFX if v.st else '')+n,b)for c in set(x.col for x in rows) for n,l,h in O[v.tier,c]for b in BANDS}
 b=Quotes(books,rank,zero,flex,names)
 a=solve(rows,b,down=down,guard=500,positive=False,nodes=nodes,**kwargs)
 by={x.asset:x for x in rows}
 if not a.get('best'):return None
 t=[by[y['asset']]for y in a['best']['inputs']]
 p=calc(t,b)
 p.update(status=a['status'],ub=a.get('upper_usd'),rank=rank+1)
 assert abs((p[['r1','ev','r3','r4'][rank]]+p['cost'])*(1-down/1e6)/NET-p['cost']-a['best']['ev_usd'])<1e-7
 return p
def compact(p):
 return [p['label'],*[round(p[k],6)for k in ('cost','ev','r3','any1','any3','fee6','win','missing','tec')],p.get('status')] if p else None
