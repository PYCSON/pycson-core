"""Independent small-market brute force vs native bounds and all-positive screens."""
from trigger311 import *
from itertools import combinations
from random import Random
def trial(r,z):
    n=14;core=z%4;D=10**10
    data=[(r.randrange(4) if z%4 else int(i>=9),r.randrange(40,155),r.randrange(D),r.randrange(3)==0)for i in range(n)]
    ranges=[(l*D//3,h*D//3,[(r.randrange(35,170)*10**6,int(r.randrange(4)!=0))for _ in range(4)])for l,h in [(0,9),(9,13),(13,16),(16,18),(18,30)]]
    text='4\n'+''.join('%s %s %s %s %d\n'%((i,)+row)for i,row in enumerate(data))+'-1\n'
    for l,h,v in ranges:text+=f'{l} {h} 4\n'+''.join(f'{c} 0 {x} {k}\n'for c,(x,k)in enumerate(v))
    def execute(name,*args):
        raw=subprocess.check_output([str(WORK/name),str(core),*map(str,args)],input=text,text=True)
        return raw.splitlines()
    results={k:[int(upper),int(b),set(map(int,ids))]for k,upper,b,count,*ids in map(str.split,execute('caps311'))}
    cap=z%7;disc=[-1,0,800,1200][z%4];ch=z%2;cut=r.randrange(0,130000000)
    def read(rows,start):
        d={}
        for line in rows:
            v=list(map(int,line.split()));d[v[0]]=dict(zip(v[start::2],v[start+1::2]))
        return d
    sv=read(execute('sieve311',cap,disc,ch,cut),4)
    ps=read(execute('pool311'),5)
    w={i:v[2]for i,v in enumerate(data)};cols={i:CORE if row[0]==core else str(row[0])for i,row in enumerate(data)}
    tightened={k:refine(a,*ranges[k-1][:2],w,cols,cap,cut)for k,a in sv.items()}
    pools=[(k,*ranges[k-1][:2],trim(a,*ranges[k-1][:2],w))for k,a in ps.items()]
    pools=[x for x in pools if x[-1]]
    fees,slopes=certificate(pools,w);check(pools,w,fees,slopes)
    rent=sum(fees.values());best={k:-4*10**18 for k in results};seen=set();wins=0
    for take in combinations(range(n),10):
        zs=[data[i]for i in take];wear=sum(t[2]for t in zs)
        j=next(k for k,(l,h,spec)in enumerate(ranges,1)if l<=wear<h)
        table=ranges[j-1][2];cc=Counter(t[0]for t in zs);cnt=sum(t[3]for t in zs)
        guarded=max(cc.values())<=6 and all(table[c][1]for c in cc)
        def gain(st=False,bp=0,changed=False):
            return sum((table[c][0]*1000+984)//985-(p*103*1000*3657*10)//3650 if st else
                table[c][0]-p*103*1039*3657*10*(10000-(bp if not changed or fresh else 0))//36500000 for c,p,x,fresh in zs)
        value=gain()
        if cc[core]==0 and value>0:
            assert set(take)<=ps.get(j,{}).keys()
            assert value<=sum(fees.get(i,0)for i in take)<=rent
            wins+=1
        if guarded and cc[core]<=cap and gain(disc<0,disc,ch)>cut:
            assert set(take)<=tightened.get(j,{}).keys()
            wins+=1
        for k,(u,b,ids)in results.items():
            if not k.startswith('pool')and not guarded:continue
            if k.startswith(('std','low'))and cc[core]>int(k[3:]):continue
            if k.startswith(('chg','d','pool0'))and cc[core]:continue
            if k.startswith('chg')and cnt!=int(k[-1]):continue
            v=gain(True)if k.startswith('low')else gain(False,int(k[1:]))if k.startswith('d')else value
            best[k]=max(best[k],v)
            if set(take)==ids:assert b==v;seen.add(k)
    for k,(upper,b,ids)in results.items():
        assert b<=best[k]<=upper,(z,k,b,best[k],upper)
        assert not ids or k in seen
    return len(results),wins
if __name__=='__main__':
    r=Random(311);tests=[trial(r,z)for z in range(96)]
    print('96 markets of 1001 combinations',tuple(map(sum,zip(*tests))))
