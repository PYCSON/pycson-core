"""Reject extrapolated cross-title bargains with real wear/price pairs."""
import argparse
from pathlib import Path
import json
from collections import Counter
import numpy as np
from scipy.optimize import Bounds,LinearConstraint,milp
import discover315 as discovery

# Two incoming titles are repriced at each physical quote's own wear, never
# at the low price of a different member of the same wear bin.
TEMPLATE={
    'MP9 | Airlock (Factory New)':('Gamma 2',1),
    'Desert Eagle | Starcade (Minimal Wear)':('Graphic Design',1),
    'AUG | Syd Mead (Factory New)':('Gamma 2',2),
    'Tec-9 | Fuel Injector (Minimal Wear)':('Gamma 2',1),
    'MP9 | Airlock (Minimal Wear)':('Gamma 2',1),
    'G3SG1 | The Executioner (Field-Tested)':('Revolver Case',2),
    'Zeus x27 | Olympus (Factory New)':('Kilowatt',2)}
MORE=('Chroma 2','Spectrum','CS20','Prisma','Dreams & Nightmares','Snakebite',
      'Glove','Breakout','Recoil','Revolution')
ANCHORS=tuple(TEMPLATE)[:2]


def case(data,percent,near):
    rows,ex,bids,limits=data
    assets=[]
    counts=Counter()
    for name,(group,qty) in TEMPLATE.items():
        counts[group]+=qty
        for w,m,r,title in rows[group]:
            if title!=name:continue
            ratio=100
            if name in ANCHORS:
                if near and int(r*100)!=(2 if name==ANCHORS[0] else 13):continue
                ratio=100-percent
            price=((round(1000*min(w,m))*ratio+99)//100)/1000
            assets.append((name,r,price,'W' if w<=m else 'Market'))
    gross=0.
    grades={'FAMAS | Roll Cage','AWP | Chrome Cannon'}
    # Intersection of all 7 guarded output classes.
    lo,hi=0.,1.
    for group,qty in counts.items():
        for title,a,b in ex[group]:
            if title in grades:
                lo=max(lo,(.0705-a)/(b-a))
                hi=min(hi,(.1495-a)/(b-a))
                suffix=' (Minimal Wear)'
            else:
                hi=min(hi,(.0695-a)/(b-a))
                suffix=' (Factory New)'
            gross+=bids[title+suffix][0]*qty/(10*len(ex[group]))
    total=[v for g,v in TEMPLATE.values()]
    m=[[int(x[0]==n) for x in assets] for n in TEMPLATE]
    m.append([x[1]*100000 for x in assets])
    opt=milp([x[2] for x in assets],integrality=1,bounds=Bounds(0.,1.),
             constraints=LinearConstraint(m,total+[lo*1e6],total+[hi*1e6]),
             options={'mip_rel_gap':0.,'time_limit':15.})
    if opt.status!=0 or abs(opt.fun-opt.mip_dual_bound)>1e-6:raise ArithmeticError('unresolved')
    picks=[x for x,q in zip(assets,opt.x) if q>.5]
    if Counter(x[0] for x in picks)!=Counter(dict(zip(TEMPLATE,total))):raise ArithmeticError('allocation')
    avg=sum(x[1] for x in picks)/10
    if not lo<=avg<hi:raise ArithmeticError('grade boundary')
    C=discovery.C
    spend=Counter()
    for n,r,price,site in picks:spend[site]+=price
    lower=C.fixed+C.site+C.buy*opt.mip_dual_bound
    return dict(gross=gross,mean=avg,observed_anchor_counts=[sum(x[0]==n for x in assets) for n in ANCHORS],
                top=gross*C.sell-C.cost(spend.values()),upper=gross*C.sell-lower,
                band=[lo,hi],discount=percent,near=near)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('folder',type=Path)
    p.add_argument('--discover',action='store_true')
    d=p.parse_args()
    data=discovery.prepare(d.folder,'D','Cla_Normal')
    if d.discover:
        print(discovery.run(data,omit=(*discovery.OMIT,*MORE),cases=((2,.7),),peak=.45))
    print(json.dumps([case(data,cut,near) for near,cut in [(False,0),(True,30),(False,30)]]))
