"""Historical, unfiltered price ladder capped by the new public ceiling.
Results combine non-synchronous quotes. No claim of execution or replenishment."""
from stress312 import *
def earlier(code):
    old=get('earlier312');now=get('pair312'+code)['top'];data={}
    prices={i:v for i,*v in src312(code,G)}
    for rank in [1,2,3]:
        top={n:min(v[rank-1],now[n])for n,v in old['top'].items()if len(v)>=rank and n in now}
        path=WORK/(code+'hist312.txt')
        with path.open('w') as h:write312(h,G,top,src312(code,G))
        raw=native(path,['B90','M90','W0'])
        z={m:s for m,s in evaluate312(raw,prices,public(top)).items() if m.endswith('-all')}
        for k,v in z.items():
            if not v.get('ids'):continue
            v['same']=[]
            for j in range(1,6):
                out=v['outcomes']
                if not all(len(old['top'][n])>=j for n,p,t in out):v['same'].append(None);continue
                gross=sum(p*min(now[n],old['top'][n][j-1])/1000 for n,p,t in out)
                v['same'].append(v['cash']+float(R)*.98*(gross-v['gross']))
            assert abs(v['same'][rank-1]-v['cash'])<1e-7
            v['inputs']=[[prices[i][0],*prices[i][2:],venue]for i,venue in zip(v['ids'],v['src'])]
        data[rank]=z
        print(code,rank,[(k,round(v.get('cash',-200),3),v.get('label'))for k,v in z.items()],flush=True)
    dump('depth312'+code,data)
if __name__=='__main__':
    with ProcessPoolExecutor(max_workers=3)as pool:list(pool.map(earlier,sys.argv[1:]))
