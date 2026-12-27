"""Offline supply and missing exit tests. Never synthesizes a missing order."""
from contextlib import contextmanager
import json
from pathlib import Path
import sys
import venue315 as v
import gate315 as gate

s,i = v.s,v.i
ST = 'StatTrak™ '
# Inputs observed and outputs needed. Explicitly excluded series remain excluded.
EXPAND = {
 'Recoil':([('P250 | Visions',.70),('Sawed-Off | Kiss♥Love',1)],
           [('AWP | Chromatic Aberration',.70),('USP-S | Printstream',.85)]),
 'Revolution':([('P2000 | Wicked Sick',1),('UMP-45 | Wild Child',1)],
               [('AK-47 | Head Shot',1),('M4A4 | Temukau',.8)]),
 'Horizon':([('Sawed-Off | Devourer',.80)],
            [('AK-47 | Neon Rider',.8),('Desert Eagle | Code Red',1)]),
 'Clutch':([('AUG | Stymphalian',.63)],
           [('M4A4 | Neo-Noir',.90),('MP7 | Bloodsport',.65)]),
 'Kilowatt':([('Zeus x27 | Olympus',.67)],
             [('AK-47 | Inheritance',.797346),('AWP | Chrome Cannon',1)]),
 'Fracture':([('XM1014 | Entombed',.50)],
             [('AK-47 | Legion of Anubis',.70),('Desert Eagle | Printstream',.8)])}


@contextmanager
def expanded():
    old = s.EX
    try:
        if set(EXPAND)&set(s.rv.ds.OMIT):
            raise ValueError('excluded series')
        s.EX = {**old,**{g:[(ST+n,0,b) for n,b in out] for g,(_,out) in EXPAND.items()}}
        yield
    finally:
        s.EX = old


def strip(pool,selected):
    cut = {(n,w) for n,w,*_ in selected['lots']}
    if len(cut)!=10:
        raise ValueError('duplicate')
    rest = [x for x in pool if (x.title,x.raw) not in cut]
    if len(pool)-len(rest)!=10:
        raise ValueError('unknown lot')
    return rest


def minimum_exit(z,ladder,shock=0.,flat=0.):
    # Implied net before a common shock. Impossible if higher than third place.
    if not 0<=shock<1 or flat<0:
        raise ValueError('assumptions')
    target=(z['spend']+flat*len(z['sources']))/(1-shock)
    gap=v.missing_floor(z['weights'],ladder,target,4)
    if gap is None:
        return None
    n,x=gap
    return dict(name=n,net=x,possible=x<=ladder[n][2][0],
                wax_face=(x+s.C.fixed)/s.C.sell if 'Waxpeer' not in dict(
                    (site,price) for price,site in ladder[n]) else None)


def brief(z):
    return None if not z else {k:y for k,y in z.items() if k!='lots'}



def old_order_sensitivity(z,book,price):
    """Hold all old exits fixed except missing Dragonfire and solve for Wildfire.
    Public W price is an optimistic test value, never a rank or a verification.
    """
    a=gate.title('AWP | Wildfire',3)
    b=gate.title('SSG 08 | Dragonfire',2)
    weights=z['weights']
    if {n for n in weights if n not in book}!={b} or a not in weights:
        return None
    ladder=v.order_depth(book)
    data={}
    for rank in (3,4):
        if any(len(ladder[n])<rank for n in weights if n!=b):
            continue
        old_sum=sum(wt*ladder[n][rank-1][0] for n,wt in weights.items() if n!=b)
        missing=((z['spend']-old_sum)/weights[b]+s.C.fixed)/s.C.sell
        result=dict(dragonfire_required=missing)
        if price is not None:
            q=old_sum+weights[b]*v.net('Waxpeer',price)-z['spend']
            result.update(assumed_dragonfire=price,conditional_net=q,
                wildfire_required=book[a][rank-1]-q/(weights[a]*s.C.sell),
                wildfire_old=book[a][rank-1])
        data[str(rank)]=result
    return data

def screen(base,schema,book,prior,feed):
    gr={x.name:x.group for x in base}
    schema=schema.copy()
    for g,(ins,_) in EXPAND.items():
        for name,b in ins:
            gr[ST+name]=g
            schema[ST+name]=(0,b)
    raw=v.intake(feed['cash'],gr,schema,{'LIS','Land'})
    spot,counts=i.unique_to(raw,[])
    wallet=v.intake(feed['wallet'],gr,schema,{'W'})
    add,more=i.unique_to(wallet,raw)
    pool=spot+add
    h,_=i.unique_to([x for x in prior if 0<=(v.DAY-x.day).days<=6],raw+wallet)
    prices=v.merge(feed['exits'])
    bb=v.rank_sites(prices)
    matched={k:[x for x in raw if x.source==k] for k in ['LIS','Land']}
    unique=[y for k,j in [('LIS','Land'),('Land','LIS')]
            for y in i.unique_to(matched[k],matched[j])[0]]+add
    single={k:i.unique_to(seq,[])[0] for k,seq in matched.items()}
    report=dict(status='observations_only',cash=counts,wallet=more,past=len(h),
                titles=len(set(x.title for x in pool)),outputs=len(bb),exclusive=len(unique))
    cases=report['search']={}
    with expanded():
        report['series']={str(r):sorted({g for sub in v.scenarios(bb,r)
                                         for g in s.groups(sub)}) for r in (3,4)}
        for name,ranks,r,caps in [('W',v.order_depth(book),3,[0,2]),
                                  ('X',bb,4,[0,1,2]),('X',bb,3,[0,2])]:
            for count in caps:
                cases[name+str(r)+'_'+str(count)]=brief(
                    v.search(pool,ranks,r,h if count else [],count))
        def solve(code,seq):
            p=gate.profile(code)
            return v.search(seq,bb,3,forced=p['allocation'],titles=p['outputs'],detail=True)
        special=report['routes']={}
        full={code:solve(code,pool) for code in gate.ROUTES}
        for code,z in full.items():
            if not z:
                special[code]=None
                continue
            other=strip(pool,z)
            special[code]=dict(full=brief(z),threshold=minimum_exit(z,bb),
                stressed=minimum_exit(z,bb,.01,.35),
                stress4=None if z['net'][3] is None else
                    .99*(z['net'][3]+z['spend'])-z['spend']-.35*len(z['sources']),
                exclusive=brief(solve(code,unique)),next=brief(solve(code,other)),
                single={k:brief(solve(code,rs)) for k,rs in single.items()})
            if code in ('631','721'):
                single_lis = special[code]['single']['LIS']
                if single_lis:
                    special[code]['stress_lis']=minimum_exit(single_lis,bb,.01,.35)
                    special[code]['old_order_sensitivity']=old_order_sensitivity(
                        single_lis,book,prices.get(gate.title('SSG 08 | Dragonfire',2),{}).get('Waxpeer'))
                alt='631' if code=='721' else '721'
                again=solve(alt,other)
                special[code].update(alternate=brief(again),
                    shared=sum((x[0],x[1]) in {(q[0],q[1]) for q in z['lots']}
                               for x in full[alt]['lots']) if full[alt] else None)
    return report


if __name__=='__main__':
    feed=json.loads(Path(sys.argv.pop()).read_text(encoding='utf-8-sig'))
    _,schema,book,base,_,_,prior,_=i.inputs()
    print(json.dumps(screen(base,schema,book,prior,feed),ensure_ascii=False,allow_nan=False,indent=2))
