"""Bound a funded batch with zero Prisma 2 and no minimum payout per outcome.
Each physical input may be used once. LP only proposes prices. Integer checks
cover all materials that can possibly participate in positive baskets."""
from routes311 import *
from scipy.optimize import linprog
from scipy.sparse import coo_matrix
D=10**10
def trim(a,l,h,w):
    # Remove items for which even the lightest or heaviest remaining nine
    # cannot reach this cell. One pass suffices for validity; repeat to tighten.
    while len(a)>=10:
        low=sorted(w[i]for i in a);mn=sum(low[:9]);mx=sum(low[-9:])
        new={i:v for i,v in a.items()if mn+max(w[i],low[9])<=h and mx+min(w[i],low[-10])>=l}
        if len(new)==len(a):return a
        a=new
    return {}
def extraction(s,g):
    path=prepare311(s,g)
    with path.open()as f:
        raw=subprocess.check_output([str(WORK/'pool311'),str(index311(g))],stdin=f,text=True)
    allcells=[];needed=set();w={}
    for line in raw.splitlines():
        j,l,h,ub,m,*x=map(int,line.split());d=dict(zip(x[::2],x[1::2]))
        needed.update(d);allcells.append((j,l,h,d))
    with path.open()as f:
        next(f)
        for row in f:
            if row.startswith('-1'):break
            b=row.split();i=int(b[0])
            if i in needed:w[i]=int(b[3])
    cells=[(j,l,h,x) for j,l,h,d in allcells if (x:=trim(d,l,h,w))]
    return cells,w,len(allcells)
def certificate(cells,w):
    # One price per material, shared across possible uses. Per-cell dual
    # includes an optional surplus for each best alternative above the 10th.
    prices={};obj=[];rows=[];rhs=[];limits=[]
    def var(cost=0,free=False):
        k=len(obj);obj.append(cost);limits.append((None,None)if free else (0,None));return k
    def add(row,b):
        rows.extend((len(rhs),k,v)for k,v in row);rhs.append(b)
    slopes={}
    for j,l,h,a in cells:
        p=var(free=True);u=var();v=var();slopes[j]=(u,v)
        bound=[(p,10),(u,h/D),(v,-l/D)]
        for i,x in a.items():
            if i not in prices:prices[i]=var(1)
            b=var();bound.append((b,1))
            add([(p,-1),(u,-w[i]/D),(v,w[i]/D),(prices[i],-1),(b,-1)],-x/1e9)
        add(bound,0)
    if not prices:return {},{}
    ii,jj,xx=zip(*rows)
    mat=coo_matrix((xx,(ii,jj)),shape=(len(rhs),len(obj))).tocsr()
    z=linprog(obj,mat,rhs,bounds=limits,method='highs')
    if not z.success:raise ArithmeticError('LP failed')
    m={j:round((z.x[u]-z.x[v])*1e9)for j,(u,v)in slopes.items()}
    values={i:max(0,math.ceil(z.x[k]*1e9))for i,k in prices.items()}
    for j,l,h,a in cells:
        rem=max(0,certify(l,h,a,w,values,m[j]))
        if rem:
            for i in a:values[i]+=(rem+10*D-1)//(10*D)
    return {i:c for i,c in values.items()if c},m
def certify(l,h,a,w,prices,m):
    return sum(sorted(((g-prices.get(i,0))*D-m*w[i]for i,g in a.items()),reverse=True)[:10])+m*(h if m>=0 else l)
def check(cells,w,prices,m):
    assert all(type(x)==int and x>=0 for x in prices.values())
    assert all(type(m[j])==int and certify(l,h,a,w,prices,m[j])<=0 for j,l,h,a in cells)
    return sum(prices.values())/1e9
def fit(s,g):
    cells,w,n=extraction(s,g);p,m=certificate(cells,w)
    b=check(cells,w,p,m)
    print(s,g,n,len(cells),len(p),b,flush=True)
    dump('rent311_'+s+'_'+g,dict(before=n,cells=len(cells),prices=p,slopes=m,ub=b))
    return b
def inspect311(s):
    a={g:fit(s,g)for g in GROUPS if get('route311_'+s+'_'+g)['pool0']['ub']>0}
    print(s,'sum',sum(a.values()),'upper',sum(a.values())-float(FIX),flush=True)
if __name__=='__main__':
    for s in sys.argv[1:]:inspect311(s)
