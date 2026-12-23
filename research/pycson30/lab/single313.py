"""Relax identity across venues but require a price associated with exactly one
quoted tradable unit in CS.TRADE. Skip same name+wear in the paired catalog.
Singleton wear still requires confirmation. Cost floor only (one funded venue).
"""
from expand313 import *
def single313(g):
    lists=get('venue313'); top=get('pair312D')['top']
    path=WORK/('single313_'+g+'.txt')
    singles={};bad=0
    for n,(p,w)in lists['store'].items():
        b,st,_=unpack(n)
        if not w or I[b][0]+('_ST'if st else '_Normal')!=g:continue
        try:t=item('manual','1','1',n,w,p)
        except (ValueError,AssertionError):bad+=1;continue
        singles[n]=p,w
    dup=set();extra={}
    def rows():
        for i,n,w,p,q,r in src312('D',g):
            if n in singles and abs(float(w)-float(singles[n][1]))<1e-7:dup.add(n)
            yield i,n,w,p,q,r
        for j,n in enumerate(sorted(set(singles)-dup)):
            p,w=singles[n];extra[10**8+j]=(n,w,p,0,0)
            yield 10**8+j,n,w,p,0,0
    with path.open('w')as f:write312(f,g,top,rows())
    raw=native(path,['B90'])
    k='B90-zero';u,b,ids=raw[k];s=[i for i in ids if i in extra]
    print(g,round(u/1.e9-float(FIX),4),len(singles),bad,len(dup),len(extra),len(s),flush=True)
    return g,dict(ub=u/1.e9-float(FIX),count=len(extra),dropped=bad,dup=len(dup),chosen=len(s))
if __name__=='__main__':
    with ProcessPoolExecutor(max_workers=2)as pool:dump('single313',dict(pool.map(single313,GROUPS)))
