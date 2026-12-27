"""Test how many past prices can bridge the three simultaneous thresholds."""
from evidence318 import *

def bridge(known,west,east,dated):
    s,g,o,rows,frames,daily=known
    added=e.old.v.intake(west+[[n,w,p/e.FX,t]for n,w,p,t in east],g,s,{'Land','Baltic','Bandit','ECO'})
    pool,_=r.unique(rows+added,[])
    points=list({(x.title,x.raw,x.face_usd,d):(x,d) for x,d in daily+f.parse_sales(dated,g,s,27)}.values())
    out={}
    def cohort(d):
        end=f.ASOF.replace(day=d)
        sample=[(x,t)for x,t in points if 0<=(end-t).days<=6]
        p=f.Replay(pool,sample,end=end)
        p.mark=[core.c.cost_at(x.face_usd,(f.ASOF-t).days)/f.r.RATE for x,t in sample]
        p.reprice(1.)
        return p
    def test(d,k,q=False):
        p=cohort(d)
        z,v=core.best(p,frames,k=k,**(dict(only_q3=True,rank=3) if q else {}))
        days=Counter(p.days[id(x)].day for x in v if id(x) in p.days)
        costs=sum(core.c.cost_at(x.face_usd,(f.ASOF-p.days[id(x)]).days)
                  if id(x) in p.days else x.face_usd*f.r.RATE for x in v)
        if abs(costs-z['cost'])>1e-6 or sum(days.values())>k or any(not 0<=d-t<=6 for t in days):
            raise ArithmeticError('invoice')
        entry={a:z[a] for a in ('net','cost','inputs','sites','mix','outcomes','margin','loss4','mean','band')}
        tag='%d_%d_%s'%(d,k,'q3' if q else 'joint')
        entry.update(receipts=z['prints'],day_count=dict(days),base_total=sum(x.face_usd for x in v if id(x) not in p.days),
                past_total=sum(x.face_usd for x in v if id(x) in p.days),
                stress=[val-.01*costs for val in z['net']])
        out[tag]=entry
        print(tag,[round(v,4) for v in z['net']],z['prints'],z['mix'],dict(days),flush=True)
        return z['margin']
    for d in (27,17,12,15):
        test(d,10)
    for d in (17,12,15,16,14,13,18,11):
        for k in range(3,11):
            if test(d,k)>=0:break
            if d==11 and k==3:break
    for k in (3,4,5,6,7):
        test(27,k,True)
    return out

if __name__=='__main__':
    res=bridge(market(load(sys.argv[1:-4])),*[json.loads(read(p)) for p in sys.argv[-4:-1]])
    Path(sys.argv[-1]).write_text(json.dumps(res,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8')
