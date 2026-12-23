"""Pair public offers by asset and content. Raw IDs are confined to scratch.
Input .tsv files must already be sorted by unique Steam asset ID."""
from routes311 import *
from contextlib import ExitStack
from functools import lru_cache
from datetime import timezone,datetime
from heapq import merge
import os
@lru_cache(maxsize=None)
def grade(n):
    base,st,_=unpack(n)
    return I[base][0]+('_ST' if st else '_Normal')
def scan312(name):
    previous=0
    with (WORK/(name+'.tsv')).open(encoding='utf8') as f:
        for row in f:
            i,n,p,w,seed,paint,kind,r=row.rstrip().split('\t')
            i=int(i);assert i>previous and 0<int(p)<10**9;previous=i
            yield i,(n,w,seed,paint,kind),int(p),int(r)if r.isdigit()else -1
def paired(left,right):
    it=scan312(left);x=next(it,None)
    for i,k,p,r in scan312(right):
        while x and x[0]<i:x=next(it,None)
        if not x:break
        if x[0]==i and x[1]==k:yield i,k,max(x[2],p),min(x[3],r)
def match(code,wx,m1,m2):
    base=get('field'+code+'312');raw=[read(WORK/(s+'.stat'))for s in (m1,m2)]
    w=paired(*wx);m=paired(m1,m2);a=next(w,None);b=next(m,None);cnt=Counter();groups=defaultdict(Counter)
    byskin=defaultdict(list);best={}
    head=dict(wx=base['info'],market=[{k:v for k,v in x.items()if k!='floor'}for x in raw],top=base['top'])
    ticks=[datetime.fromtimestamp(x['ts'],timezone.utc) for x in raw]
    assert ticks[0]<ticks[1]
    head['skew']=[int((stamp(base['info'][u]['t'])-t).total_seconds())for u,t in zip(wx,ticks)]
    assert max(map(abs,head['skew']))<=180
    with ExitStack() as stack:
        temp=stack.enter_context((WORK/('join312'+code+'.private')).open('w',encoding='utf8'))
        files={g:stack.enter_context(gzip.open(LAB/(code+'312_'+g+'.gz'),'wt',encoding='utf8',compresslevel=2))for g in GROUPS}
        num=Counter()
        while a or b:
            if a and (not b or a[0]<b[0]):i,k,p,_=a;a=next(w,None);q=r=0
            elif b and (not a or b[0]<a[0]):i,k,q,r=b;b=next(m,None);p=0
            else:
                i,k,p,_=a;_,j,q,r=b;a=next(w,None);b=next(m,None)
                if k!=j:cnt['conflict']+=1;continue
            n,w0,ss,pidx,kind=k;g=grade(n);num[g]+=1
            cls='dual'if p and q else 'wax'if p else 'market'
            for d in [cnt,groups[g]]:
                d[cls]+=1;d['assets']+=1
                if q and r>=90:d['m90']+=1
                if p and q:
                    d['cheaper'if q<p else 'equal'if q==p else 'dearer']+=1
                    if q<p and r>=90:d['cheaper90']+=1
            if p and q and r>=90:
                byskin[g].append((p-q)/p)
            if q:best[n]=min(q,best.get(n,q))
            files[g].write(f'{num[g]}\t{n}\t{w0}\t{p}\t{q}\t{r}\n')
            temp.write(f'{i}\t{g}\t{num[g]}\t{n}\t{w0}\t{ss}\t{pidx}\t{kind}\n')
    import statistics
    head['counts']=dict(cnt);head['groups']={g:dict(v)for g,v in groups.items()}
    head['medians']={g:statistics.median(a) for g,a in byskin.items()if a}
    if byskin:head['median']=statistics.median(chain.from_iterable(byskin.values()))
    assert cnt['dual']+cnt['wax']+cnt['conflict']==sum(base['live'].values())
    dump('pair312'+code,head);print(code,head['skew'],cnt,head.get('median'),flush=True)
def reindex(codes):
    # An ID can disappear then return. Merge every pair via one asset ordering.
    import itertools
    def it(code):
        with (WORK/('join312'+code+'.private')).open(encoding='utf8')as f:
            for row in f:
                i,g,j,key=row.rstrip().split('\t',3)
                yield int(i),code,g,int(j),key
    m={c:{g:[0]for g in GROUPS}for c in codes};n=Counter();conflict=0
    for _,t in itertools.groupby(merge(*(it(c)for c in codes)),key=lambda z:z[0]):
        rows=list(t);g=rows[0][2]
        if len({(r[2],r[-1])for r in rows})!=1:
            conflict+=1;idx=0
        else:n[g]+=1;idx=n[g]
        for _,c,grade,j,key in rows:
            v=m[c][grade];assert j==len(v);v.append(idx)
    for c in codes:
        for g in GROUPS:assert len(m[c][g])==get('pair312'+c)['groups'][g]['assets']+1
    dump('map312'+codes,dict(indices=m,count=dict(n),conflicts=conflict))
    print(codes,sum(n.values()),conflict)
if __name__=='__main__':
    if len(sys.argv)>2:match(*sys.argv[1:])
    else:reindex(sys.argv[1])
