"""Stress prices and coverage once the target is frozen. All amounts USD."""
from evidence318 import *

# Raw exit ladders are provided by the caller. Only budget summaries exported.
TITLES=['Glock-18 | Gold Toof (Field-Tested)','M4A1-S | Vaporwave (Minimal Wear)',
        'AK-47 | Nightwish (Field-Tested)','MP9 | Starlight Protector (Field-Tested)']
TITLES=['StatTrak™ '+n for n in TITLES]


def budget(amount,cost,net):
    margin=min(net[0]-1.,net[1]-core.c.EPS,net[2])
    return dict(third=amount+(net[1]-core.c.EPS)/f.r.RATE,
                joint=amount+margin/f.r.RATE,
                stress=amount+(margin-.01*cost)/(1.01*f.r.RATE))


def recheck(known,west,east,dated,books):
    s,g,o,rows,frames,daily=known
    added=e.old.v.intake(west+[[n,w,p/e.FX,t] for n,w,p,t in east],g,s,{'Land','Baltic','Bandit','ECO'})
    pool,_=r.unique(rows+added,[])
    points=list({(x.title,x.raw,x.face_usd,d):(x,d)for x,d in daily+f.parse_sales(dated,g,s,27)}.values())
    focus={}
    def solve(label,base,prints,regions,k,allowed=None):
        b=[x for x in base if not allowed or x.title in allowed]
        q=[(x,d)for x,d in prints if not allowed or x.title in allowed]
        end=max(d for x,d in q) if q else None
        p=f.Replay(b,q,end=end)
        p.mark=[core.c.cost_at(x.face_usd,(f.ASOF-d).days)/f.r.RATE for x,d in q]
        p.reprice(1.)
        z,v=core.best(p,regions,k=k)
        if z is None:
            focus[label]=None
            return []
        entry={a:z[a]for a in ('mix','net','margin','loss4','cost','peak','inputs','sites','prints')}
        entry.update(stress=[a-z['cost']*.01 for a in z['net']])
        focus[label]=entry
        print(label,z['mix'],z['prints'],[round(a,4)for a in z['net']],flush=True)
        return v
    oneweek=lambda n:[(x,d)for x,d in points if n-6<=d.day<=n]
    train=oneweek(17)
    later=oneweek(27)
    # Hold the winning three titles fixed. Even disjoint periods are not
    # forward tests of profitability: exit prices are still held constant.
    fit=solve('earlier',[],train,frames,10)
    sizes=Counter(x.title for x in fit)
    counts=Counter(x.title for x,d in later)
    focus['availability']={t:[sizes[t],counts[t]]for t in sizes}
    solve('repeat_exact_titles',pool,later,frames,10,sizes)
    # Allow any title, keep the two collections and both
    # corresponding output grades identical to those used in training.
    selected=next((a,b,gg,book)for a,b,gg,book in frames
                  if a<=sum(x.wear for x in fit)/10<b)
    groups={'Glove','Breakout'}
    target={g:selected[2][g]for g in groups}
    region=[(a,b,target,book)for a,b,gg,book in frames if all(gg.get(g)==t for g,t in target.items())]
    # Rebalance freely across the two groups, a generous relaxation.
    solve('repeat_two_series',pool,later,region,10)
    solve('repeat_two_series_two',pool,later,region,2)
    solve('same_week_no_lis',r.unique([x for x in rows+added if x.source!='LIS'],[])[0],later,frames,10)
    solve('same_week_old',r.unique(rows,[])[0],later,frames,10)
    for mode,levels in books.items():
        if len(levels)!=4 or min(map(len,levels))<5:
            raise ValueError('depth')
        q={t:[[i,1,x,None]for i,x in enumerate(l)]for t,l in zip(TITLES,levels)}
        restricted=core.tiles(o,q,False)
        # A single outside venue for the currently visible materials.
        land=r.unique([x for x in added if x.source=='Land'],[])[0]
        for k in (2,6,7,10):
            tag=mode+str(k)
            chosen=solve(tag,land,later,restricted,k)
            if chosen:
                face=sum(x.face_usd for x in chosen if x.source=='Land')
                record=focus[tag]
                record.update(land=face,budget=budget(face,record['cost'],record['net']))
    return focus

if __name__=='__main__':
    res=recheck(market(load(sys.argv[1:-5])),*[json.loads(read(p)) for p in sys.argv[-5:-1]])
    Path(sys.argv[-1]).write_text(json.dumps(res,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8')
