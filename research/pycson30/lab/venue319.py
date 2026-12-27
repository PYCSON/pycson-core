"""Separate the cost of losing a website from losing its apparent inventory."""
import json
from pathlib import Path
import sys

import numpy as np
from scipy.sparse import vstack,csr_matrix

from evidence318 import core,e,f,r,read,load,market
from fixed318 import TITLES,budget

GA='Gallery'
G55={GA:5,'CS20':5}
G46={GA:4,'Dreams & Nightmares':6}


def solve(mix,blocks,asks,past):
    panel=f.Replay([x for x in asks if x.group in mix],
                   [(x,d) for x,d in past if x.group in mix],end=f.ASOF)
    extra=csr_matrix([[int(x.group==GA) for x in panel.seq]])
    panel.matrix=vstack([panel.matrix,extra],format='csc')
    panel.lb=np.r_[panel.lb,mix[GA]]
    panel.ub=np.r_[panel.ub,mix[GA]]
    z,chosen=core.best(panel,blocks,k=2,exact=False)
    if z is None:
        return None
    assert z['mix']==mix
    regular=[x for x in chosen if id(x) not in panel.days]
    receipts=[x for x in chosen if id(x) in panel.days]
    face=sum(x.face_usd for x in regular)
    history=sum(core.c.cost_at(x.face_usd,(f.ASOF-panel.days[id(x)]).days) for x in receipts)
    assert abs(z['cost']-face*f.r.RATE-history)<1e-6
    return dict(cost=z['cost'],net=z['net'],ask_face=face,history_count=len(receipts),
                history_face=sum(x.face_usd for x in receipts),ask_caps=budget(face,z['cost'],z['net']))


def compare(known,west,east,dated,books,site='LIS'):
    s,g,o,rows,frames,daily=known
    added=e.old.v.intake(west+[[n,w,p/e.FX,t] for n,w,p,t in east],g,s,{'Land','Baltic','Bandit','ECO'})
    raw=rows+added
    excluded=[x for x in raw if x.source==site]
    others=[x for x in raw if x.source!=site]
    conditions=dict(original=r.unique(raw,[])[0],without_site=r.unique(others,[])[0],
                    without_components=r.unique(others,excluded)[0])
    sales={(x.title,x.raw,x.face_usd,d):(x,d) for x,d in daily+f.parse_sales(dated,g,s,27)}
    # Keep the same dated substitutes in every scenario; remove overlaps
    # from the ask side only. Absence of overlap does not prove independence.
    recent=[(x,d) for x,d in sales.values() if 0<=(f.ASOF-d).days<=6]
    base=[]
    for l,h,gg,b in frames:
        if not G55.keys()<=gg.keys():
            continue
        chosen={k:gg[k] for k in G55}
        names=[n for pair in chosen.values() for n in pair]
        if not all(n.endswith('(Field-Tested)') for n in names):
            continue
        bk={name:b[name] for name in names}
        if base and abs(base[-1][1]-l)<1e-12 and base[-1][2:]==(chosen,bk):
            l=base.pop()[0]
        base.append((l,h,chosen,bk))
    q={t:[[i,1,x,None] for i,x in enumerate(line)]
       for t,line in zip(TITLES,books['refresh'],strict=True)}
    updated=core.tiles(o,q,False)
    return {name:{tag:solve(mix,blocks,asks,recent) for tag,asks in conditions.items()}
            for name,mix,blocks in [('g55',G55,base),('g46',G46,updated)]}


if __name__=='__main__':
    answer=compare(market(load(sys.argv[1:-4])),*[json.loads(read(p)) for p in sys.argv[-4:]])
    print(json.dumps(answer,ensure_ascii=False,indent=2,allow_nan=False))
