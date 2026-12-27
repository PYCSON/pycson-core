"""3.17 supply attribution. Local-only snapshots. Single order book per name,
never turning another buyer's request or a historical sale into a live ask.
"""
from collections import Counter
import json
from pathlib import Path
import sys

import conditional315 as core

f, e = core.f, core.e
GA, CS = core.GA, core.CS
unique = e.old.lab.i.unique_to


def parse(rows, groups, schema):
    good=[]
    rejected=Counter()
    for row in rows:
        try:
            good.extend(e.old.v.intake([row],groups,schema,{'LIS','Land'}))
        except ValueError as err:
            if str(err)!='ambiguous float':
                raise
            rejected[str(err)]+=1
    return good,dict(rejected)


def result(panel, blocks, count=0, joint=False, **kw):
    # Report the exact max third separately from the max lower envelope.
    opts={} if joint else dict(only_q3=True,rank=3)
    z,v=core.best(panel,blocks,k=count,**opts,**kw)
    if not z:
        return None
    # A quote and a sale with overlapping float uncertainties cannot be two units.
    if any(x.overlaps(y) for j,x in enumerate(v) for y in v[:j]):
        raise ArithmeticError('overlap')
    z['sale_days']=len({panel.days[id(x)]for x in v if id(x)in panel.days})
    return z


def run(data, more, low, deep, secondary, *, threshold=False):
    schema,groups,out=core.catalog(data[0],core.FIVE+f.ORDER)
    base,book,past=core.archived(data[:17])
    asks,dom,ps,raw,extra=data[17:]
    known=base+e.old.v.intake(asks+[[n,w,p/e.FX,s] for n,w,p,s in dom+extra['asks']],
                             groups,schema,{'ECO','Land','LIS'})
    fresh,err=parse(more,groups,schema)
    additional,err2=parse(low,groups,schema)
    if err:
        raise ValueError('incomplete targeted sample')
    newonly,news=unique(fresh,known)
    allrows=known+additional+fresh
    joint,stats=unique(allrows,[])
    if len(set().union(raw,book,deep,secondary))!=sum(map(len,(raw,book,deep,secondary))):
        raise ValueError('alternate ladder requires explicit policy')
    newbooks={**deep,**secondary}
    frames=core.tiles(out,{**raw,**newbooks},True,fixed=book)
    if threshold:
        import limit317
        return limit317.run(joint,frames)
    daily=past+f.parse_sales(ps,groups,schema,27)
    last=[(x,d)for x,d in daily if 0<=(f.ASOF-d).days<=6]
    panel=f.Replay(joint,last,end=f.ASOF)
    def observed(pool):
        return result(f.Replay(unique(pool,[])[0],[]),frames)
    no_lis=[x for x in allrows if x.source!='LIS']
    lis=[x for x in allrows if x.source=='LIS']
    not_linked=unique(no_lis,lis)[0]
    oldblocks=core.tiles(out,raw,True,fixed=book)
    # Low-priced update and new low-wear pools have no guaranteed common clock.
    ablation=dict(old=result(f.Replay(unique(known,[])[0],[]),oldblocks),
                  depth_only=observed(known),
                  before_repricing=observed(known+additional+newonly),
                  new_target_only=observed(fresh),lis_only=observed(lis),
                  no_lis=observed(no_lis),no_lis_overlap=observed(not_linked),
                  neither_core=result(panel,frames,exclude=lambda x:x.group in (GA,CS)))
    history={str(i):result(panel,frames,i) for i in (0,1,2,3,4,5,10)}
    balanced={str(i):result(panel,frames,i,True)for i in (0,2,10)}
    for study in (history,balanced):
        for k,z in study.items():
            if z['prints']>int(k) or z['theoretical_slots'] or z['fraction']!=1:
                raise ArithmeticError('non-observed discount')
    cuts=dict(third=core.discount(panel,frames,0,3,only_q3=True)['cut'],
              joint=core.discount(panel,frames,0,4)['cut'])
    sub={g:out[g]for g in (GA,CS)}
    dist={t:v for t,v in {**raw,**extra['books']}.items()
          if any(t.startswith(n+' (')for group in sub.values()for n,_,_ in group)}
    eco=core.tiles(sub,dist,False)
    limits=core.bids({k:extra['books'][k] for k in (core.AUG,core.WW,core.BS)})
    paired=core.pair_budget(joint,eco,limits,prints=daily)['0.42']
    pair_cost=paired['stress']['0']['cost']
    pair_net=paired['stress']['0']['net']
    paired['stress_1pct']=[v-.01*pair_cost for v in pair_net]
    paired['stress_remove_next']={}
    for title,orders in eco[0][-1].items():
        paired['stress_remove_next'][title]=(pair_net[2]+.25*(1-e.LOSS)*
            (orders[5][0]-orders[4][0]) if len(orders)>=6 else None)
    eligible=core.passive(joint,eco,limits)
    return f.r.audit.rounded(dict(
        scope='Asynchronous paper research, not executable. USD net per contract unless marked CNY.',
        screening=dict(original=len(known),targeted=len(fresh),new_supply=news,
            low_wear=len(additional),rejected=err2,combined=stats,
            not_linked=len(not_linked),new_books=len(newbooks),
            new_bids=sum(map(len,newbooks.values())),
            limited=sum(x[3] is not None for rows in newbooks.values() for x in rows),
            tiles=len(frames),prior_tiles=len(oldblocks),sales=len(last)),
        comparison=ablation,third=history,joint=balanced,discount_scenarios=cuts,
        hypothetical_eco_pair=paired,
        hypothetical_passive_eco={k:v for k,v in eligible.items() if k in ('0','1','2','6','7','8')}))


if __name__=='__main__':
    requested=sys.argv[-1]=='--limits'
    if requested:
        sys.argv.pop()
    if len(sys.argv)!=27:
        raise SystemExit('22 conditional315 arguments then TARGETED LOW_WEAR NEW_BOOKS OTHER_BOOKS')
    root,depth,first,second,*rest = sys.argv[1:]
    def read(p):
        return Path(p).read_text(encoding='utf-8-sig')
    data = [root,json.loads(read(depth)),*(list(map(json.loads,read(p).splitlines()))
            for p in (first,second)),*(json.loads(read(p)) for p in rest)]
    print(json.dumps(run(data[:22],*data[22:],threshold=requested),ensure_ascii=False,allow_nan=False,indent=2))
