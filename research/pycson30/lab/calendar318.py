"""Date filter and negative controls for retrospective replacement prices."""
from evidence318 import *
from datetime import timedelta

def check(known,west,east,undated,dated):
    s,g,o,rows,frames,daily=known
    added=e.old.v.intake(west+[[n,w,p/e.FX,t]for n,w,p,t in east],g,s,{'Land','Baltic','Bandit','ECO'})
    pool,_=r.unique(rows+added,[])
    marks=e.old.v.intake(undated,g,s,{'skinport','float','youpin'})
    rec={}
    for x,d in daily+f.parse_sales(dated,g,s,27):
        rec[x.title,x.raw,x.face_usd,d]=x,d
    points=list(rec.values())
    def linked(x):
        return [d for v,d in points if v.title==x.title and abs(v.raw-x.raw)<1e-8 and
                x.face_usd==v.face_usd and x.source=='float']
    matches=[x for x in marks if linked(x)]
    nonmatched=[x for x in marks if not linked(x)]
    result=dict(dates=len(points),matched=len(matches),unmatched=len(nonmatched),checks={})
    def run(label,items,k,joint,marks=None,rate=1.):
        p=f.Replay(pool,items,end=f.ASOF)
        if marks is not None:
            p=f.Replay(pool+marks,[])
            p.n=len(pool)
            p.mark=[x.face_usd for x in marks]
        p.reprice(rate)
        z,v=core.best(p,frames,k=k,**({} if joint else dict(only_q3=True,rank=3)))
        hits=[x for x in v if id(x) in p.days or (marks and x in marks)]
        lines=dict(mix=z['mix'],net=z['net'],margin=z['margin'],loss4=z['loss4'],cost=z['cost'],
            k=k,objective='joint' if joint else 'q3',ordinary_fraction=rate,
            records=len(marks if marks is not None else items),
            substitutes=dict(Counter(x.title for x in hits)),sub_count=len(hits),
            extra_hold_days=sum((f.ASOF-p.days[id(x)]).days for x in hits if id(x) in p.days))
        result['checks'][label]=lines
        print(label,[round(x,4)for x in z['net']],z['mix'],len(hits),flush=True)
    week=[(x,d)for x,d in points if 0<=(f.ASOF-d).days<=6]
    for k in (2,10):
        run('week'+str(k),week,k,False)
        run('week_joint'+str(k),week,k,True)
    for k in (2,4,10):
        run('unlinked'+str(k),[],k,True,nonmatched)
    # Separate rolling 7-day windows. Charge all inventory to the common
    # reference date. No substitution from a different window is permitted.
    # Use cohort end dates only, since subsets cannot improve an optimum.
    for end in sorted({d for x,d in points}):
        sample=[(x,d)for x,d in points if 0<=(end-d).days<=6]
        if any(end<d<=min(t for _,t in sample)+timedelta(days=6) for x,d in points):
            continue
        shifted=[core.c.cost_at(x.face_usd,(f.ASOF-d).days)/f.r.RATE for x,d in sample]
        p=f.Replay(pool,sample,end=end)
        p.mark=shifted
        p.reprice(1.)
        for k in (2,10):
            z,v=core.best(p,frames,k=k,only_q3=True,rank=3)
            tag='rolling'+str(k)+'_'+str(end.day)
            result['checks'][tag]=dict(mix=z['mix'],net=z['net'],cost=z['cost'],k=k,
                sub_count=z['prints'],records=len(sample),end=str(end),
                extra_hold_days=sum((f.ASOF-p.days[id(x)]).days for x in v if id(x) in p.days))
            print(tag,[round(x,4) for x in z['net']],z['prints'],flush=True)
    return result

if __name__=='__main__':
    res=check(market(load(sys.argv[1:-5])),*[json.loads(read(p)) for p in sys.argv[-5:-1]])
    Path(sys.argv[-1]).write_text(json.dumps(res,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8')
