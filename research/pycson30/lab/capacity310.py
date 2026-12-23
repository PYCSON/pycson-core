"""Can the search escape its two common Prisma 2 outputs? Upper bounds on
profitable pairs use LP multipliers as suggestions only, then integer arithmetic."""
from tight310 import *
from scipy.optimize import linprog
from itertools import combinations_with_replacement
D=10**10
CORE='The Prisma 2 Collection'
def two(a,b,tab):
    # Exact scaled upper bound from an arbitrary set of multipliers.
    # Remaining constraints: each physical item may be used at most once.
    # Relax ten items, Prisma 2 count and sum of wear in each basket.
    cols=[]
    for j,(lo,hi,n,items)in enumerate([a,b]):
        for i,c in items.items():cols.append((j,i,c))
    ids={x:k for k,x in enumerate(sorted({i for j,i,c in cols}))}
    v=len(cols)
    m=np.zeros((4,v));w=np.zeros((4,v));u=np.zeros((len(ids),v))
    for k,(j,i,c)in enumerate(cols):
        m[j*2,k]=1;m[j*2+1,k]=tab[i][1]
        w[j*2,k]=tab[i][0]/D;w[j*2+1,k]=-w[j*2,k]
        u[ids[i],k]=1
    rhs=[a[1]/D,-a[0]/D,b[1]/D,-b[0]/D]+[1]*len(ids)
    z=linprog([-c/1e9 for j,i,c in cols],np.vstack([w,u]),rhs,m,[10,a[2],10,b[2]],bounds=(0,None),method='highs')
    def cert(prices,slopes):
        sums=0;largest=Counter()
        for j,(lo,hi,n,items)in enumerate([a,b]):
            p,r=prices[2*j:2*j+2];t=slopes[j]
            sums+=(10*p+n*r)*D+t*(hi if t>0 else lo)
            for i,c in items.items():
                w,core=tab[i]
                largest[i]=max(largest[i],(c-p-r*core)*D-t*w)
        return (sums+sum(largest.values())+D-1)//D
    if z.success:
        prices=[round(-x*1e9)for x in z.eqlin.marginals]
        slopes=[round((z.ineqlin.marginals[k+1]-z.ineqlin.marginals[k])*1e9)for k in (0,2)]
        return cert(prices,slopes)
    # Infeasibility itself is not accepted on floating point evidence.
    # A separating ray can give a negative integer upper bound.
    ray=linprog([10,a[2],10,b[2]]+rhs,A_ub=-np.vstack([m,w,u]).T,b_ub=np.zeros(v),bounds=[(-1,1)]*4+[(0,1)]*len(rhs))
    if ray.success and ray.fun<0:
        prices=[round(x*10**18) for x in ray.x[:4]]
        slopes=[round((ray.x[4+k]-ray.x[5+k])*10**18)for k in (0,2)]
        return cert(prices,slopes)
    return cert([0]*4,[0]*2)

def case(s):
    g='Cla_ST';cells=screen(s,g);wanted=set(chain.from_iterable(x[3]for x in cells));data={}
    with gzip.open(LAB/(s+'_'+g+'.tsv.gz'),'rt',encoding='utf8')as f:
        for row in f:
            i,n,p,w=row.strip().split('\t')
            if int(i)in wanted:data[int(i)]=item('manual',i,i,n,w,int(p))
    q=public(get(s)['top']);tab={i:(int(x.w*D),int(x.col==CORE))for i,x in data.items()}
    options=[];both=None;minimum=10;observed=10;pending=0
    for k,l,h,a in cells:
        # Verify the same two output names over the entire expanded interval.
        for w in [l,h+10]:
            names=[n for n,v in outputs('Cla',CORE,True,F(w,D*10))]
            if both is None:both=names
            assert names==both and len(names)==2 and 508*D//100<=l<h<=5352*D//1000
        rows=[(i,data[i].col,tab[i][0],a[i],tab[i][1])for i in a]
        for j in range(7):
            verdict,ids,steps=prove(rows,l,h,j,maxsteps=100000)
            if verdict=='none':continue
            options.append((l,h,j,a))
            minimum=min(minimum,j)
            if verdict=='open':pending+=1;continue
            t=[data[i]for i in ids]
            if evaluate(t,q):
                p=report(t,q);c,r,_=model('lean')
                if p['gross']*r-p['ask']*c>0 and min(o['q'][0]for o in p['out'])*9506*98>=12000*10000*100:
                    observed=min(observed,j)
    quotes=[q.quote(n,v) for n,v in outputs('Cla',CORE,True,F(53,100))]
    assert both==[n for n,v in outputs('Cla',CORE,True,F(53,100))]
    # Conservative floor on net proceeds. Probability per output = j / 20.
    gross=F(sum(quotes),1000)*F(9506,10000)*F(98,100)*F(99,100)
    rows=[]
    for a,b in combinations_with_replacement(options,2):
        cap=two(a,b,tab)
        exposure=math.floor(gross*a[2]*b[2]*10**9/400)
        rows.append((cap,exposure))
    assert minimum>0 and max(c for c,e in rows)>0
    x=dict(minimum=minimum,observed=observed,open=pending,total=len(rows),joint=max(c for c,e in rows)/1e9,
           maxBreak=max(c/e for c,e in rows)*100,at5=max(c*20-e for c,e in rows)/2e10,
           at10=max(c*10-e for c,e in rows)/1e10)
    print(s,x,flush=True)
    return s,x
if __name__=='__main__':
    with ProcessPoolExecutor(max_workers=2)as pool:dump('capacity310',dict(pool.map(case,SLICES+NEW)))
