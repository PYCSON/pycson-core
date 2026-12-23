"""LP proposes scarcity prices. The C++ integer oracle certifies them on all items."""
from deck39 import *
def market(s,g='Cla_ST'):
    rows={};tier,st=g.split('_');cs=groups(tier);q=public(get(s)['top'])
    with (WORK/(s+'-'+g+'.txt')).open()as f:
        head=next(f)
        for row in f:
            if row.startswith('-1'):break
            i,c,p,w,h=map(int,row.split());rows[i]=c,p,w
    groups0=defaultdict(list)
    for i,(c,p,w) in rows.items():groups0[c].append(p)
    cheap={c:sorted(z)[:6]for c,z in groups0.items()}
    active=[];k=10**15;tail=['-1']
    for l,h,v in windows(tier,st=="ST",q,set(cs)):
        a={cs.index(c):math.ceil(F(gain,1800000)*F(9506,10000)*F(98,100)*10**9)for c,(gain,floor) in v.items() if c in cs and floor*9506*98>=12000*10000*100}
        prices=[(p,a[c])for c in a for p in cheap.get(c,())]
        if len(prices)<10:continue
        low,high=math.floor(l*10**10)-10,math.ceil(h*10**10)
        tail.append(f'{low} {high} {len(a)}')
        tail.extend(f'{c} 0 {g} 1'for c,g in a.items())
        if sum(sorted(g-p*1030000 for p,g in prices)[-10:])<=0:continue
        k=min(k,sum(sorted(p for p,g in prices)[:10]))
        active.append((low/1e10,high/1e10,a))
    return rows,active,k,head,'\n'.join(tail)+'\n'
def check(m,charges):
    rows,active,k,head,tail=m
    assert all(type(p)==int and p>0 and int(i)in rows for i,p in charges.items())
    inp=head+''.join(f'{i} {c} {p+charges.get(str(i),0)} {w} 0\n'for i,(c,p,w)in rows.items())+tail
    res=subprocess.check_output([str(WORK/'sweep39'),'-1'],input=inp,text=True)
    ub=int(res.split()[1])/1e9
    if ub>0:raise ArithmeticError(str(ub))
    cap=F(k*103,100000);tax=F(sum(charges.values())*103,100000)
    # Ignore all carrying cost, allow all renewals and reinvestment, no top-ups.
    cash=F(985,1000)*FX*(cap+tax)-FX-F(1039,1000)*cap-F(35,100)
    return dict(cap=float(cap) if charges else None,pay=float(tax),bound=float(cash) if charges else None,after=ub,n=len(charges))
def find(m):
    import numpy as np
    from scipy.optimize import linprog
    from scipy.sparse import coo_matrix
    rows,cells,k,head,tail=m
    pool=defaultdict(list)
    for i,(c,p,w) in rows.items():pool[c].append((i,p*.00103,w/1e10))
    pool={c:np.asarray(v) for c,v in pool.items()}
    # For each cell constrain a capped repeatable-item relaxation via its
    # supporting line. Charge individual items only once in the master.
    con=[];obj=[];bnd=[];links=[]
    def var(cost=0,free=False):
        obj.append(cost);bnd.append((None if free else 0,None));return len(obj)-1
    for lo,hi,g in cells:
        t=var(free=True);x=var();y=var()
        parts={t:10,x:hi,y:-lo}
        for c,gain in g.items():
            if c not in pool:continue
            z=var();parts[z]=6
            links.append((t,x,y,z,c,gain/1e9))
        con.append((parts,-.00003))
    first=len(obj)
    tax={};ids={}
    for c,v in pool.items():ids[c]=np.asarray([tax.setdefault(int(i),var(1))for i in v[:,0]])
    vec=np.zeros(len(obj))
    for step in range(80):
        cnt=0
        for t,x,y,z,c,g in links:
            a=pool[c];err=g-vec[t]-vec[z]-a[:,1]-(vec[x]-vec[y])*a[:,2]-vec[ids[c]]
            j=np.argmax(err)
            if err[j]>1e-7:
                w=a[j,2]
                con.append(({t:-1,z:-1,x:-w,y:w,ids[c][j]:-1},a[j,1]-g));cnt+=1
        if not cnt:break
        ii,jj,xx=zip(*((r,j,v)for r,(co,b)in enumerate(con)for j,v in co.items()))
        mat=coo_matrix((xx,(ii,jj)),shape=(len(con),len(obj))).tocsr()
        lp=linprog(obj,mat,[b for co,b in con],bounds=bnd,method='highs')
        if not lp.success:raise ValueError(lp.message)
        vec=lp.x
        print(step,cnt,len(con),lp.fun,flush=True)
    return {str(i):math.ceil(vec[j]/.00103)for i,j in tax.items() if vec[j]>1e-8}
def certify(arg):
    s,g,fit=arg
    m=market(s,g)
    p='rent39_'+s+'_'+g
    if fit:
        prices={}
        try:check(m,prices)
        except ArithmeticError:prices=find(m)
        b=check(m,prices)
        dump(p,prices)
    else:b=check(m,get(p))
    print('CERT',s,g,b,flush=True)
    return b
if __name__=='__main__':
    with ProcessPoolExecutor(max_workers=3)as pool:
        args=[('union39',g)for g in GROUPS] if '--union'in sys.argv else [('future39',g)for g in GROUPS]+[(s,'Cla_ST')for s in SLICES[:-1]]
        list(pool.map(certify,[(s,g,'--fit'in sys.argv)for s,g in args]))
