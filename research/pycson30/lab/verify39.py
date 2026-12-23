"""Small-market oracle. Exhaustive enumeration is independent of the C++ search."""
from itertools import combinations
from random import Random
from pathlib import Path
import subprocess, re
from collections import Counter
def trial(seed,binary):
    r=Random(seed)
    n=14;d=10**10
    a=[(r.randrange(4)if seed%3 else int(i>=11),r.randrange(12,200),r.randrange(d),r.randrange(4)==0)for i in range(n)]
    cells=[(lo*d//3,hi*d//3,[(r.randrange(1,300)*10**6,r.randrange(1,300)*10**6,int(r.randrange(6)!=0))for j in range(4)])for lo,hi in [(0,11),(11,14),(14,16),(16,19),(19,30)]]
    txt='4\n'+''.join('%s %s %s %s %d\n'%((i,)+x) for i,x in enumerate(a))+'-1\n'
    for l,h,v in cells:
        txt+=f'{l} {h} 4\n'+''.join('%s %s %s %s\n'%((i,)+y)for i,y in enumerate(v))
    raw=subprocess.check_output([str(binary),'2'],input=txt,text=True)
    out={k:list(map(int,v))for k,*v in map(str.split,raw.splitlines())}
    neg=-4*10**18;opt={k:neg for k in out};seen=set()
    for ids in combinations(range(n),10):
        z=[a[i]for i in ids];w=sum(x[2] for x in z)
        _,_,v=next((l,h,v)for l,h,v in cells if l<=w<h)
        cols=Counter(x[0]for x in z);new=sum(x[3]for x in z)
        for k,(ub,b,_,*chosen)in out.items():
            if k not in ('plain','threeNew') and max(cols.values())>6:continue
            if k not in ('plain','mix','unit') and not all(v[c][2]for c in cols):continue
            if (k=='threeNew'and new<3)or ((k=='oneNew'or k.startswith('fresh'))and not new):continue
            if k.startswith('other')and 2 in cols:continue
            cut=int(re.search(r'\d+',k)[0])if k.startswith(('fresh','cut','other'))else 0
            value=sum(v[c][int(k not in ('plain','mix'))]-p*107017*3657*10*(100-(cut if f or not k.startswith('fresh')else 0))//365000 for c,p,_,f in z)
            opt[k]=max(opt[k],value)
            if sorted(chosen)==list(ids):
                assert b==value;seen.add(k)
    for k,(ub,b,*_)in out.items():
        assert b<=opt[k]<=ub,(seed,k,b,opt[k],ub)
        if b!=neg:assert k in seen
    return len(out)
if __name__=='__main__':
    print('exhaustive checks',sum(trial(i,Path(__file__).resolve().parent.parent/'work'/'sweep39')for i in range(40)))
