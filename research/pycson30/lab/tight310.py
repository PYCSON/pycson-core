"""Resolve inconclusive price probes by integer enumeration on the surviving cells."""
from disjoint310 import *
from itertools import accumulate

def prove(rows,l,h,need,ban=False,maxsteps=2_000_000):
    # rows (id, collection, wear, scaled optimistic profit, changed)
    # Any feasible prefix has completion value <= the largest score on
    # the suffix plus the cost of relaxing the wear interval. Ignore
    # the per-collection cap in the bound, but enforce it when branching.
    rows=[r for r in rows if not ban or r[1] not in BLOCK]
    if len(rows)<10:return 'none',[],0
    D=10**10
    def score(x,m):return x[3]*D-x[2]*m
    def colour(x):return x[4] if need>=0 else 0
    parts=[[x for x in rows if colour(x)==c]for c in range(2)]
    n=max(0,need)
    if len(parts[0])<10-n or len(parts[1])<n:return 'none',[],0
    def upper(m):
        return m*(h if m>0 else l)+sum(sum(sorted((score(x,m)for x in p),reverse=True)[:k])for p,k in zip(parts,(10-n,n)))
    lo,hi=-10**14,10**14
    while lo<hi:
        t=(lo+hi)//2
        if upper(t+1)<upper(t):lo=t+1
        else:hi=t
    if upper(lo)<=0:return 'none',[],1
    rows.sort(key=lambda r:-score(r,lo))
    slopes={0,lo,lo//2,lo*2,lo+10**8,lo-10**8,lo+5*10**8,lo-5*10**8}
    def prep(m):
        v=[([],[])];a=[[],[]]
        for r in reversed(rows):
            j=colour(r)
            a[j]=sorted(a[j]+[score(r,m)],reverse=True)[:10]
            v.append(tuple([0]+list(accumulate(xs)) for xs in a))
        return v[::-1][:-1]
    tables=[(m,prep(m))for m in sorted(slopes,key=upper)]
    visits=0;pick=[];freq=Counter()
    def go(i,a,b,w,g):
        nonlocal visits
        visits+=1
        if visits>maxsteps:raise TimeoutError
        if a+b==0:return g>0 and l<=w<=h
        if len(rows)-i<a+b:return False
        for m,v in tables:
            c,d=v[i]
            if len(c)<=a or len(d)<=b or g*D+c[a]+d[b]+m*((h if m>0 else l)-w)<=0:return False
        row=rows[i];key=row[1];fresh=colour(row)
        if (b if fresh else a) and freq[key]<6:
            pick.append(row[0]);freq[key]+=1
            if go(i+1,a-(1-fresh),b-fresh,w+row[2],g+row[3]):return True
            freq[key]-=1;pick.pop()
        return go(i+1,a,b,w,g)
    try:ok=go(0,10-n,n,0,0)
    except (TimeoutError,RecursionError):return 'open',[],visits
    return ('possible'if ok else 'none'),pick,visits

def solve(s,g,keys):
    cells=screen(s,g);wanted=set(chain.from_iterable(x[3]for x in cells));data={}
    with gzip.open(LAB/(s+'_'+g+'.tsv.gz'),'rt',encoding='utf8')as f:
        for row in f:
            i,name,p,w=row.strip().split('\t')
            if int(i)in wanted:data[int(i)]=item('manual',i,i,name,w,int(p))
    q=public(get(s)['top']);delta=changed(s,g);out={}
    for k in keys:
        status='none';steps=0;ev=None;found=[]
        for _,l,h,cols in cells:
            rows=[(i,data[i].col,int(data[i].w*10**10),gain,int(i in delta))for i,gain in cols.items()]
            r,ids,n=prove(rows,l,h,int(k[-1])if k.startswith('cheap')else -1,k=='other')
            steps+=n
            if r=='none':continue
            status='open'
            if ids:
                ten=[data[i]for i in ids]
                if not evaluate(ten,q):continue
                p=report(ten,q);c,b,_=model(k);v=p['gross']*b-p['ask']*c
                if v>0 and min(o['q'][0]for o in p['out'])*9506*98>=12000*10000*100:
                    assert len(set(ids))==10 and all(safe(x,'away')for x in ten)
                    if k=='other':assert all(x.col not in BLOCK for x in ten)
                    if k.startswith('cheap'):assert len(set(ids)&delta)==int(k[-1])
                    status='positive';ev=v;found=ids;break
        out[k]=dict(result=status,steps=steps,ev=ev,ids=found)
    print(s,g,out,flush=True)
    return out

def refine():
    z=[]
    for s in SLICES+NEW:
        for g in GROUPS:
            a=get('result310_'+s+'_'+g)
            keys=[k for k in ('lean','other','cheap1','cheap2','cheap3','cheap4')if (a.get(k,{}).get('upper')or -999)>0>=a[k].get('ev',0)]
            if keys:z.append(dict(s=s,g=g,extra=solve(s,g,keys)))
    return z
if __name__=='__main__':dump('refined310',refine())
