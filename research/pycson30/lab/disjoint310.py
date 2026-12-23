"""Compare the best single basket with two simultaneous baskets.
Exact screening, then numerical MILP. Positive witnesses get exact re-pricing."""
from experiment310 import *
from itertools import combinations_with_replacement
import numpy as np
from scipy.optimize import milp,Bounds,LinearConstraint
from scipy.sparse import coo_matrix
def screen(s,g):
    with (WORK/(s+'-'+g+'.txt')).open()as f:
        output=subprocess.check_output([str(WORK/'screen310')],stdin=f,text=True)
    cells=[]
    for line in output.splitlines():
        j,l,h,ub,*pairs=map(int,line.split())
        cells.append((j,l,h,dict(zip(pairs[::2],pairs[1::2]))))
    return cells

def fit(cells,data,q):
    rows=[];v=[];upper=[];lower=[];buckets=[];unique=defaultdict(list)
    def bound(d,lo,hi):
        j=len(lower);lower.append(lo);upper.append(hi)
        rows.extend((j,k,x)for k,x in d.items())
    for j,l,h,cols in cells:
        part=defaultdict(list);ix={}
        if len(cols)<10:return {'s':'none'}
        for i in cols:
            k=len(v);v.append(i);ix[k]=data[i]
            unique[i].append(k);part[data[i].col].append(k)
        buckets.append(ix)
        bound({k:1 for k in ix},10,10)
        bound({k:float(x.w)for k,x in ix.items()},l/1e10-1e-9,h/1e10+1e-9)
        for a in part.values():
            if len(a)>6:bound({k:1 for k in a},0,6)
        bound({**{k:cols[v[k]]/1e9 for k in ix},-1:-1},0,np.inf)
    if len(unique)<10*len(cells):return {'s':'none'}
    for a in unique.values():
        if len(a)>1:bound({k:1 for k in a},0,1)
    m=len(v);ii,jj,x=zip(*[(j,k if k>=0 else m,z)for j,k,z in rows])
    mat=coo_matrix((x,(ii,jj)),shape=(len(lower),m+1)).tocsr()
    limit=LinearConstraint(mat,lower,upper)
    fun=np.array([0.]*m+[-1.])
    low=[0.]*m+[0.];high=[1.]*m+[np.inf]
    for attempt in range(10):
        z=milp(fun,integrality=[1]*m+[0],bounds=Bounds(low,high),constraints=limit,
            options={'time_limit':30,'mip_rel_gap':1e-7})
        if z.status==2:return dict(s='none')
        if z.x is None:return dict(s='timeout')
        bad=False;recipes=[]
        for b,(j,l,h,cols)in zip(buckets,cells):
            take=[k for k in b if z.x[k]>.5];ten=[b[k]for k in take]
            assert len(ten)==10 and max(Counter(x.col for x in ten).values())<=6
            if evaluate(ten,q) is not None:
                p=report(ten,q)
                cost,rate,_=model('lean');ev=p['gross']*rate-p['ask']*cost
                pred=sum(cols[v[k]]for k in take)/1e9
                if min(o['q'][0]for o in p['out'])*9506*98>=12000*10000*100 and abs(ev-pred)<1e-7:
                    vals=sorted(o['q'][0]for o in p['out'])
                    recipes.append(dict(ids=list(p['d']),label=p['label'],gross=p['gross'],ask=p['ask'],ev=ev,
                        single=val(p['gross'],p['ask'],200),loss=sum(o['p']for o in p['out']if o['q'][0]/1000*rate<p['ask']*cost),
                        peak=p['peak'],limitPct=100*ev/(rate*p['gross']),floor=min(vals)/1000))
                    continue
            bad=True
            from scipy.sparse import csr_matrix
            constraint=csr_matrix(([1.]*10,([0]*10,take)),shape=(1,m+1))
            if type(limit)!=list:limit=[limit]
            limit.append(LinearConstraint(constraint,-np.inf,9))
        if bad:continue
        assert len(set(chain.from_iterable(x['ids']for x in recipes)))==10*len(cells)
        return dict(s='ok'if z.status==0 else 'limited',recipes=recipes,margin=min(x['ev']for x in recipes))
    return dict(s='precision')
def examine(s,g='Cla_ST'):
    cells=screen(s,g);need=set(chain.from_iterable(v[3]for v in cells));data={};signature=Counter()
    with gzip.open(LAB/(s+'_'+g+'.tsv.gz'),'rt',encoding='utf8')as f:
        for ln in f:
            i,n,p,w=ln.strip().split('\t')
            signature[n,w]+=1
            if int(i)in need:
                t=item('manual',i,i,n,w,int(p));assert safe(t,'away');data[int(i)]=t
    q=public(get(s)['top']);r=dict(zones=len(cells),kept=len(need))
    candidates=[]
    for j in [1,2]:
        a=[];states=Counter()
        for pool in combinations_with_replacement(cells if j==1 else candidates,j):
            v=fit(pool,data,q);states[v['s']]+=1
            if v['s']!='none'and j==1:candidates.append(pool[0])
            if 'margin' in v:a.append(v)
        best=max(a,key=lambda v:v['margin'],default=None)
        r[str(j)]=dict(states=states,best=best)
        if best:
            for p in best['recipes']:
                t=[data[int(i)]for i in p['ids']]
                p['sig']=[[x.full,x.raw,signature[x.full,x.raw]]for x in t]
    dump('pair310_'+s+'_'+g,r)
    print(s,g,len(cells),len(need),[(r[str(j)]['states'],(r[str(j)]['best'] or {}).get('margin'))for j in [1,2]],flush=True)
if __name__=='__main__':
    with ProcessPoolExecutor(max_workers=3)as pool:
        jobs=[pool.submit(examine,s,g)for s in sys.argv[1:]for g in GROUPS if (get('result310_'+s+'_'+g)['lean']['upper']or -999)>0]
        for j in jobs:j.result()
