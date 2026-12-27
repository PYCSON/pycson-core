"""Counterfactual ceilings for the observed masks, and replacement sensitivity."""
from evidence318 import *
from itertools import combinations

def support(known,west,east,dated,books):
    s,g,o,rows,frames,daily=known
    added=e.old.v.intake(west+[[n,w,p/e.FX,t] for n,w,p,t in east],g,s,{'Land','Baltic','Bandit','ECO'})
    pool,_=r.unique(rows+added,[])
    points=list({(x.title,x.raw,x.face_usd,d):(x,d)for x,d in daily+f.parse_sales(dated,g,s,27)}.values())
    recent=[(x,t) for x,t in points if 0<=(f.ASOF-t).days<=6]
    panel=f.Replay(pool,recent,end=f.ASOF)
    out={}
    for rate in (1.,.96,.94):
        panel.reprice(rate)
        plan,v=core.best(panel,frames,k=2)
        reg=sum(x.face_usd for x in v if id(x) not in panel.days)
        out['two_'+str(round(rate*100))]=dict(net=plan['net'],stress=[v-.01*plan['cost'] for v in plan['net']],
                ordinary=reg,prints=plan['prints'],mix=plan['mix'],loss4=plan['loss4'],
                joint_cut_from_this_point=-plan['margin']/reg/f.r.RATE)
    panel.reprice(1.)
    z,v=core.best(panel,frames,k=7,rank=3,only_q3=True)
    frozen=[x for x in v if id(x) in panel.days]
    if (len(frozen)!=7 or z['mix']!={'Gallery':4,'Dreams & Nightmares':6} or
            any(x.title!=core.WW for x in v if id(x) not in panel.days)):
        raise ValueError('selected 4+6 route changed')
    # Wholly separate on-sale set. Freeze all seven receipts, require three
    # real listings of the same skin and preserve the exact protected band.
    land=r.unique([x for x in added if x.source=='Land' and x.title==core.WW],[])[0]
    left,right=z['band']
    low=left*10-sum(x.wear-x.uncertainty for x in frozen)
    high=right*10-sum(x.wear+x.uncertainty for x in frozen)
    options=sorted(((sum(x.face_usd for x in picks),picks) for picks in combinations(land,3)
                 if low<=sum(x.wear-x.uncertainty for x in picks) and
                 sum(x.wear+x.uncertainty for x in picks)<high and not list(e.old.s.conflicts(frozen+list(picks)))),
                 key=lambda p:p[0])
    price,trio=options[0]
    survive=[min((c for c,q in options if x not in q),default=None)for x in trio]
    out['trio']=dict(seen=len(land),count=len(options),cost=price,wear=sum(x.raw for x in trio),
                     ceiling_before_trio_error=high,receipt_face=sum(x.face_usd for x in frozen),
                     prices_without_one=survive,disjoint=min((c for c,q in options if all(x not in trio for x in q)),default=None))
    print(out)
    return out

if __name__=='__main__':
    res=support(market(load(sys.argv[1:-5])),*[json.loads(read(p)) for p in sys.argv[-5:-1]])
    Path(sys.argv[-1]).write_text(json.dumps(res,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8')
