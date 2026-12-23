"""Prove minimum cumulative ask reduction in USD on fixed listings / unchanged quotes."""
from public38 import *
def case(stem):
    group='Cla_Normal';q=public(get(stem)['top'])
    a={x.asset:x for x in fetch(group,stem) if safe(x,'one')}
    results={}
    for k in ['away','one']:
        pool={i:x for i,x in a.items()if safe(x,k)}
        r=best(pool,q,shock=200,limit=180000)
        p=r['p']
        if p:
            r['min_mills']=max(0,math.ceil((1-r['ub'])*1000/float(A)-1e-8))
            r['reach_mills']=math.ceil((1-p['extra'])*1000/float(A))
            assert p['ask']-r['reach_mills']/1000>5
            r['options']=[i for i,z in p['d'].items()if z[0]>r['reach_mills']]
            assert val(p['gross'],p['ask']-r['reach_mills']/1000,200)>=1-1e-8
            print(stem,k,r['status'],r['min_mills'],r['reach_mills'],round(p['extra'],4),len(r['options']),flush=True)
        results[k]=r;dump('floor38_'+stem,results)
if __name__=='__main__':
    with ProcessPoolExecutor(max_workers=2)as p:list(p.map(case,sys.argv[1:]))
