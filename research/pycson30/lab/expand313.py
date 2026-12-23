"""Optimistic price screen across two feeds and two indicative lists.
Unlimited replacement at each list minimum, even if the precise wear differs.
Retains the known physical wear universe, no additional units and no extra fees.
This deliberately unrealistic stress cannot prove any executable transaction.
"""
from solve313 import *
def expand(g):
    lists=get('venue313'); top=get('pair312D')['top']
    reduced=Counter();path=WORK/('more313_'+g+'.txt')
    def rows():
        for i,n,w,p,q,r in src312('D',g):
            y=offer(p,q,r,'B90')
            if not y:continue
            v=y[0];p1=lists['lis'].get(n,v);p2=lists['store'].get(n,[v])[0]
            better=min(v,p1,p2)
            if better<v:reduced['lis'if p1<=p2 else 'store']+=1
            yield i,n,w,better,0,0
    with path.open('w')as f:write312(f,g,top,rows())
    raw=native(path,['B90'])
    after={k.split('-')[1]:u/1e9-float(FIX)for k,(u,b,ids)in raw.items()}
    base=get('screen312_D_'+g)
    before=base['B90-zero']['ub']
    assert after['zero']+1e-6>=max(base[m+'-zero']['cash']for m in ['W0','M90','B90'])
    print(g,round(before,3),round(after['zero'],3),reduced,flush=True)
    return g,dict(before=before,after=after['zero'],changed=dict(reduced))
if __name__=='__main__':
    with ProcessPoolExecutor(max_workers=2)as pool:dump('expand313',dict(pool.map(expand,GROUPS)))
