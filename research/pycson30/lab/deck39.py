"""Prepare an integer relaxation. Each TSV ID is local to one panel and grade."""
from public38 import *
from reverse38 import windows
import subprocess,os
from decimal import Decimal
SLICES=['pulse','ahead','final38','hold38','noon','later381','market39','future39']
MAP={'ahead':'map_ahead','hold38':'map_hold38','final38':'map_final38','later381':'map381_later381','future39':'map39_future39'}
WORK=LAB.parent/'work'
def changed(s,g):
    if s not in MAP:return set()
    m=get(MAP[s])[g]
    return set(m['new'])|set(m['cuts'])
BLOCK={'The Gallery Collection','The Prisma 2 Collection','The Kilowatt Collection','The Danger Zone Collection','The CS20 Collection'}
def groups(group):
    return sorted({c for (t,c),outs in O.items()if t==group and c!=ARAB and not any(isT(n)for n,l,h in outs)})
def prep(arg):
    s,g=arg
    group,st=g.split('_');st=st=='ST'
    kept=groups(group)
    ci={c:i for i,c in enumerate(kept)};index={}
    delta=changed(s,g);rc=cnt=nc=0
    top=get(s)['top']
    q=public(top);stem=WORK/(s+'-'+g+'.txt')
    with stem.open('w',encoding='utf8') as f:
        print(len(kept),file=f)
        with gzip.open(LAB/(s+'_'+g+'.tsv.gz'),'rt',encoding='utf8') as stream:
            for row in stream:
                i,n,p,w=row.rstrip().split('\t');i=int(i)
                if n not in index:
                    z,ss,band0=unpack(n);t,c,l,h=I[z]
                    assert ss==st and t==group
                    scale=math.lcm(l.denominator,h.denominator);index[n]=(ci.get(c,-1),int(l*scale),int(h*scale),scale)
                k,l,h,scale=index[n]
                if k<0:continue
                rc+=1
                u,v=map(int,Decimal(w).as_integer_ratio());wn=(u*100*scale-l*v)*10**10//((h-l)*v)
                assert 0<=wn<=10**10 and int(p)>0
                cnt+=1;nc+=int(i in delta)
                f.write(f'{i} {k} {int(p)} {wn} {int(i in delta)}\n')
        print('-1',file=f)
        for l,h,v in windows(group,st,q,set(kept)):
            print(math.floor(l*10**10)-10,math.ceil(h*10**10),len(v),file=f)
            for c,(gain,floor) in v.items():
                full=F(gain,1800000)*R*10**9
                print(ci[c],math.ceil(full),math.ceil(full*F(98,100)),int(floor*9506*98>=12000*10000*100),file=f)
    print('staged',s,g,cnt,nc,flush=True)
if __name__=='__main__':
    WORK.mkdir(exist_ok=True)
    with ProcessPoolExecutor(max_workers=3)as pool:list(pool.map(prep,[(s,g) for s in sys.argv[1:] for g in GROUPS]))
