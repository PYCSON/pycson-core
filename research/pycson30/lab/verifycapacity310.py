"""Independent exhaustive checks for the tightened screen and joint upper bound."""
from capacity310 import *
from itertools import combinations
from random import Random
def small(r):
    rows=[(i,r.randrange(3),r.randrange(D),r.randrange(-5000,1800),r.randrange(2))for i in range(14)]
    l=r.randrange(2*D,6*D);h=l+r.randrange(1,3*D)
    good=set()
    for v in combinations(rows,10):
        if max(Counter(x[1]for x in v).values())>6:continue
        if l<=sum(x[2]for x in v)<=h and sum(x[3]for x in v)>0:good.add(sum(x[4]for x in v))
    for j in [-1]+list(range(11)):
        status,ids,_=prove(rows,l,h,j)
        assert status in ('none','possible')
        assert (status=='possible')==(bool(good)if j==-1 else j in good)
    # Force actual signals as well as marginal misses in the native screen.
    txt='3\n'+''.join(f'{i} {c} {r.randrange(50,130)} {w} {flag}\n'for i,c,w,v,flag in rows)+'-1\n'
    price=[int(line.split()[2])for line in txt.splitlines()[1:-1]]
    gains=[r.randint(65,110)*10**6 for _ in range(3)]
    txt+=f'{l} {h} 3\n'+''.join(f'{i} {v} {v} 1\n'for i,v in enumerate(gains))
    raw=subprocess.check_output([str(WORK/'screen310')],input=txt,text=True)
    got=set(map(int,raw.split()[4::2]))
    for v in combinations(rows,10):
        if max(Counter(x[1]for x in v).values())>6:continue
        if l<=sum(x[2]for x in v)<=h:
            amount=sum((gains[c]*1000+984)//985-price[i]*103*1000*3657*10//3650 for i,c,*_ in v)
            if amount>0:assert {i for i,*_ in v}<=got
def double(r):
    tab={i:(r.randrange(D),r.randrange(2))for i in range(21)}
    def cell(lo,hi):
        ids=list(range(lo,hi));r.shuffle(ids)
        w=sum(tab[i][0]for i in ids[:10]);n=sum(tab[i][1]for i in ids[:10])
        return w-D,w+D,n,{i:r.randint(-500,600)*10**6 for i in ids}
    def feasible(x):
        lo,hi,n,c=x
        for t in combinations(c,10):
            if sum(tab[i][1]for i in t)==n and lo<=sum(tab[i][0]for i in t)<=hi:yield set(t),sum(c[i]for i in t)
    a=cell(0,12);b=cell(9,21);v=two(a,b,tab)
    best=max((x+y for t,x in feasible(a) for u,y in feasible(b)if not t&u),default=None)
    if best is not None:assert v>=best
    return best is not None
if __name__=='__main__':
    r=Random(310)
    for _ in range(120):small(r)
    count=sum(double(r)for _ in range(100))
    print('120 screens, 1440 quota decisions, 100 pair checks with',count,'feasible')
    assert count>0
