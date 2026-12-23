"""USD on both input venues, Waxpeer paired proxy at exit. No trades.
Producer for one or more independent paired reads and a lookahead comparator."""
from routes311 import *
from functools import lru_cache
from datetime import datetime,timezone
STD=('W0','M90','B90','B100','B0')
COST_MIN=float(CARRY*F(1039,1000)-F(985,1000)*FX)
EXTRA_FIXED=.35*float(CARRY)
def src312(code,g):
    with gzip.open(LAB/(code+'312_'+g+'.gz'),'rt',encoding='utf8')as f:
        for row in f:
            i,n,w,p,q,r=row.rstrip().split('\t')
            yield int(i),n,w,int(p),int(q),int(r)
def offer(p,q,r,m):
    if m[0]=='W'or r<int(m[1:]):q=0
    if m[0]=='M':p=0
    if not p and not q:return None
    return (p,'W')if p and (not q or p<=q)else(q,'M')
def describe(g):
    tier,st=g.split('_')
    kept=sorted(c for t,c in O if t==tier)
    idx={c:i for i,c in enumerate(kept)}
    return tier,st=='ST',idx
def write312(f,g,top,rows):
    tier,st,idx=describe(g)
    print(len(idx),idx.get(CORE,-1),file=f)
    @lru_cache(None)
    def meta(n):
        z,ss,b=unpack(n);t,c,l,h=I[z];assert ss==st and t==tier
        scale=math.lcm(l.denominator,h.denominator)
        return idx[c],scale,int(l*scale),int(h*scale)
    active=set()
    for i,n,w,p,q,r in rows:
        j,scale,l,h=meta(n);active.add(j)
        u,v=Decimal(w).as_integer_ratio()
        weight=(100*scale*u-l*v)*10**10//((h-l)*v)
        assert 0<=weight<=10**10
        f.write(f'{i} {j} {weight} {p} {q} {r}\n')
    print(-1,file=f)
    away=set(groups(tier))
    for l,h,v in windows(tier,st,public(top),{c for c,j in idx.items()if j in active}):
        print(math.floor(l*10**10)-10,math.ceil(h*10**10),len(v),file=f)
        for c,(gain,floor) in v.items():
            full=F(gain,1800000)*R*F(98,100)*10**9
            print(idx[c],math.ceil(full),int(floor*9506*98>=12000*10000*100),int(c in away),file=f)
def native(path,modes):
    with open(path)as f:
        raw=subprocess.check_output([str(WORK/'cross312'),*modes],stdin=f,text=True)
    return {k:(int(u),int(b),list(map(int,ids)))for k,u,b,c,*ids in map(str.split,raw.splitlines())}
def actual(ten,sources,book,k):
    assert len({x.asset for x in ten})==len(ten)==len(sources)==10
    if not evaluate(ten,book):return
    p=report(ten,book)
    cc=Counter(x.col for x in ten);mc=cc[CORE]
    gate=min(x['q'][0] for x in p['out'])*9506*98>=12000*10000*100
    if k!='pool' and (max(cc.values())>6 or not gate):return
    if k!='all' and not all(safe(x,'away')for x in ten):return
    if k in ('zero','lean','pool') and mc:return
    spend=Counter()
    for v,x in zip(sources,ten):spend[v]+=x.price
    r,g=p['ask'],p['gross']
    before=g*float(R)*.98-r*float(A)
    fixed=float(FIX)+(len(spend)-1)*EXTRA_FIXED
    cash=before-fixed-COST_MIN*sum(max(0,5-x*.00103)for x in spend.values())
    low=g*model('lean')[1]-r*model('lean')[0]
    def value(v):return v*float(R)*.98-r*float(A)-fixed-COST_MIN*sum(max(0,5-x*.00103)for x in spend.values())
    return dict(label=p['label'],ask=r,gross=g,core=mc,peak=p['peak'],mcount=sources.count('M'),mspend=spend['M']/1000,
        before=before,low=low,cash=cash,down5=value(g*.95),risk=sum(o['p']for o in p['out']if value(o['q'][0]/1000)<0),
        outcomes=[[o['n'],o['p'],o['q'][0]]for o in p['out']],ids=[int(x.asset)for x in ten],src=sources)
def evaluate312(raw,prices,book):
    out={}
    for ky,(u,b,ids)in raw.items():
        m,k=ky.split('-')
        ub=None if u< -3*10**18 else u/1e9-(0 if k in ('pool','lean')else float(FIX))
        a=out[ky]=dict(ub=ub)
        if not ids:continue
        ten=[];sources=[]
        for i in ids:
            n,w,p,q,r=prices[i]
            price,venue=offer(p,q,r,m)
            ten.append(item('manual',str(i),str(i),n,w,price));sources.append(venue)
        z=actual(ten,sources,book,k)
        if not z:a.update(rejected=True);continue
        assert b<=u and -2e-8<=b/1e9-z['low' if k=='lean'else 'before']<6e-8
        a.update(z)
    return out
def basket(args):
    code,g=args;path=WORK/(code+'312_'+g+'.txt')
    top=get('pair312'+code)['top']
    with path.open('w',encoding='utf8')as f:write312(f,g,top,src312(code,g))
    raw=native(path,STD)
    wanted={i for _,_,ids in raw.values()for i in ids}
    prices={i:a for i,*a in src312(code,g)if i in wanted}
    out=evaluate312(raw,prices,public(top))
    dump('screen312_'+code+'_'+g,out)
    print(code,g,[(k,round(out[k].get('cash',-99),3),round(out[k]['ub']or -99,3))for k in ('W0-zero','M90-zero','B90-zero','B90-std','B90-all')],flush=True)
if __name__=='__main__':
    WORK.mkdir(exist_ok=True)
    with ProcessPoolExecutor(max_workers=3)as pool:list(pool.map(basket,[(code,g)for code in sys.argv[1:]for g in ['Cla_ST','Res_ST','Cla_Normal','Mil_ST','Res_Normal','Mil_Normal','Ind_Normal','Con_Normal']]))
