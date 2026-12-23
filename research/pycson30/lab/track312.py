"""Track the same 10 assets through three paired observations. Daylight between
panels depends on source clocks. No transfer, ownership, or reserved quote is implied."""
from basket312 import *
from heapq import merge
import itertools
from collections import defaultdict
CODES='ABC'
def meta(code):
    d=get('pair312'+code);t1,t2=[[int(stamp(v[k]).timestamp()) for v in d['wx'].values()]for k in ['t','bid']]
    t3=[v['ts']for v in d['market']]
    return dict(first=min(t1+t2+t3),end=max(t1+t2+t3),second=min(t1[1],t2[1],t3[1]),wx=t1,exit=t2,market=t3,
        counts=d['counts'],skew=d['skew'],median=d['median'])
def merged(g,idx):
    def rows(c):
        z=0
        for i,n,w,p,q,r in src312(c,g):
            j=idx[c][g][i]
            if j:
                assert j>z;z=j
                yield j,n,w,p,q if r>=90 else 0
    for j,t in itertools.groupby(merge(*(rows(c)for c in CODES)),key=lambda z:z[0]):
        a=list(t);assert len({r[1:3]for r in a})==1
        p,q=(min((r[k]for r in a if r[k]),default=0) for k in [3,4])
        if p or q:yield j,a[0][1],a[0][2],p,q,90
def summarize(prices,arr,book,mode,times):
    seen=set();fees=0.;ten=[];ve=[];ask=0;miss=0
    for table,(j,t) in zip(prices,arr):
        if j not in table:miss+=1;continue
        n,w,p,q,r=table[j];opt=offer(p,q,r,'B90')
        if opt is None:miss+=1;continue
        price,venue=opt
        fees+=((times[-1]-times[t])/86400*.05/365)*(price/1000*1.03*1.039+(.35 if venue not in seen else 0))
        seen.add(venue);ask+=price
        ten.append(item('manual',str(j),str(j),n,w,price));ve.append(venue)
    a=actual(ten,ve,book,mode) if not miss else None
    return dict(missing=miss,exposure=ask/1000,carry=fees,market=ve.count('M'),net=a['cash']-fees if a else None)
def fixed(g,idx,top):
    start=get('screen312_A_'+g)
    keys=['B90-all','B90-zero']
    target={idx['A'][g][j]for m in keys for j in start[m]['ids']}
    tables=[]
    for c in CODES:
        ix=idx[c][g];v={ix[j]:x for j,*x in src312(c,g)if ix[j]in target and ix[j]}
        tables.append(v)
    times=[meta(c)['end']for c in CODES]
    result={};book=public(top)
    for ky in keys:
        seq=start[ky]['ids']
        def order(j):
            u=idx['A'][g][j]
            if not u:return(0,j)
            n,w,p,q,r=tables[0][u];return (q-p if p and q and r>=90 else 0,j)
        ids=[idx['A'][g][j]for j in sorted(seq,key=order)]
        assert 0 not in ids and len(set(ids))==10
        schedules=dict(first=[0]*10,last=[2]*10,staged=[0]*3+[1]*3+[2]*4,six=[0]*6+[2]*4)
        def oracle(j,t):
            if j not in tables[t]:return 1e12
            y=offer(*tables[t][j][2:],'B90')
            return y[0]if y else 1e12
        schedules['oracle']=[min(range(3),key=lambda t:(oracle(j,t),-t)) for j in ids]
        result[ky]={m:summarize([tables[t]for t in arr],list(zip(ids,arr)),book,ky.split('-')[1],times)for m,arr in schedules.items()}
    return result
def portfolio(g):
    idx=get('map312ABC')['indices'];top=get('pair312C')['top'];z=fixed(g,idx,top)
    path=WORK/('union312_'+g+'.txt');rep=WORK/('index312_'+g+'.txt')
    def tee(f):
        for row in merged(g,idx):
            print(*row,sep='\t',file=f);yield row
    with path.open('w')as f,rep.open('w',encoding='utf8')as fp:write312(f,g,top,tee(fp))
    raw=native(path,['B90','M90','W0']);wanted={i for _,_,ids in raw.values()for i in ids}
    prices={}
    with rep.open(encoding='utf8')as f:
        for line in f:
            i,s=line.split('\t',1)
            if int(i)in wanted:
                n,w,p,q,r=s.rstrip().split('\t');prices[int(i)]=(n,w,int(p),int(q),int(r))
    upper=evaluate312(raw,prices,public(top))
    dump('track312_'+g,dict(fixed=z,union=upper))
    print(g,z['B90-all']['staged'],upper['B90-zero']['ub'],flush=True)
if __name__=='__main__':
    WORK.mkdir(exist_ok=True)
    with ProcessPoolExecutor(max_workers=2)as pool:list(pool.map(portfolio,GROUPS))
