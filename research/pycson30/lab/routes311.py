"""Reprice an entire panel, including physical material-change quotas."""
from experiment310 import *
import time
HISTORY=SLICES+NEW
LIVE311=['start311','later311','end311']
MAP.update(later311='map310_later311',end311='map310_end311')
CORE='The Prisma 2 Collection'
def obtain(s,g,ids):
    data={}
    with gzip.open(LAB/(s+'_'+g+'.tsv.gz'),'rt',encoding='utf8')as f:
        for r in f:
            i,n,p,w=r.strip().split('\t')
            if i in ids:data[i]=item('manual',i,i,n,w,int(p))
    assert len(data)==len(set(ids))
    return data

def price311(ten,q,label='std0'):
    assert len(set(t.asset for t in ten))==len(ten)==10 and all(safe(t,'away')for t in ten)
    if not evaluate(ten,q):return None
    p=report(ten,q);count=Counter(t.col for t in ten)
    i=count.get(CORE,0)
    if not label.startswith('pool'):
        if max(count.values())>6 or min(x['q'][0] for x in p['out'])*9506*98<12000*10000*100:return None
    limit=int(label[3:])if label.startswith(('std','low'))else int(label[4:])if label.startswith('pool')else 0
    if i>limit:return None
    rate=float(R)*.98;cost=float(A)
    if label.startswith('low'):cost,rate,_=model('lean')
    if label.startswith('d'):cost*=1-int(label[1:])/10000
    net=p['gross']*rate-p['ask']*cost
    full=val(p['gross'],p['ask'],200)
    adjusted=net if label.startswith(('low','pool'))else net-float(FIX)
    if label.startswith(('std','chg')):adjusted=full
    return dict(ask=p['ask'],gross=p['gross'],label=p['label'],core=i,peak=p['peak'],ids=list(p['d']),
        exitMin=min(x['q'][0] for x in p['out'])/1000,card=full,ev=adjusted,beforeFixed=net,
        slack=(p['gross']*float(R)*.98-float(FIX)-1)/float(A),
        outcomes=[[x['n'],x['p'],x['q'][0]] for x in p['out']])

def prepare311(s,g):
    WORK.mkdir(exist_ok=True)
    path=WORK/(s+'-'+g+'.txt')
    if not path.is_file():prep((s,g))
    return path
def index311(g):
    return next((i for i,c in enumerate(groups(g.split('_')[0]))if c==CORE),-1)
def raw311(s,g,discounts=()):
    with prepare311(s,g).open()as f:
        t=subprocess.check_output([str(WORK/'caps311'),str(index311(g)),*map(str,discounts)],stdin=f,text=True)
    return {k:(int(u),int(b),ids)for k,u,b,c,*ids in map(str.split,t.splitlines())}
def run311(args):
    s,g=args;raw=raw311(s,g)
    data=obtain(s,g,set(chain.from_iterable(i for u,b,i in raw.values())))
    delta=changed(s,g);q=public(get(s)['top']);out={}
    for k,(u,b,ids)in raw.items():
        fix=0 if k.startswith(('low','pool'))else float(FIX)
        z=out[k]=dict(ub=u/1e9-fix if u>-3*10**18 else None)
        if not ids:continue
        p=price311([data[i]for i in ids],q,k)
        assert p and b<=u and -1e-8<=b/1e9-p['beforeFixed']<5e-8,(k,ids,b,p)
        z.update(**p,changed=len(set(map(int,ids))&delta))
        if k.startswith('chg'):assert z['changed']==int(k[-1])
    dump('route311_'+s+'_'+g,out)
    print(s,g,*[k+' '+str(tuple(round(v,5)if v!=None else None for v in [out[k].get('ev'),out[k]['ub']]))for k in ['std0','low0','pool0','d500']],flush=True)
if __name__=='__main__':
    for s in sys.argv[1:]:
        with ProcessPoolExecutor(max_workers=2)as pool:list(pool.map(run311,[(s,g) for g in GROUPS[::-1]]))
