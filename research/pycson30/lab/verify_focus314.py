"""Independent all-in integer model for the selected 3.14.8 baskets."""
from pathlib import Path
from collections import defaultdict
import argparse
import json
import zipfile
import numpy as np
from scipy.optimize import milp, Bounds, LinearConstraint
from scipy.sparse import coo_matrix
import focus314 as f


def exact(inventory,profile):
    # One binary per listing/site and per venue, two continuous shortfalls.
    n=len(inventory)
    sites=('W','Market')
    by=defaultdict(list)
    entries=[]
    lower=[]
    upper=[]
    def rule(values,lo,hi):
        entries.extend((len(lower),i,v) for i,v in values)
        lower.append(lo)
        upper.append(hi)
    for i,r in enumerate(inventory):
        by[r[1]].append(i)
    for indices in by.values():
        if len(indices)>1:
            rule([(i,1) for i in indices],0,1)
    for group,num in profile['allocation'].items():
        rule([(i,1) for i,x in enumerate(inventory) if x[0]==group],num,num)
    # Reconstruct target inequalities from each individual output skin.
    for g,a,b,k in profile['outputs'].values():
        lo=f.model.EDGES[k]+(f.model.GUARD if k else 0.)
        hi=f.model.EDGES[k+1]-(f.model.GUARD if k<4 else 0.)
        rule([(i,10000*x[4]*(b-a)) for i,x in enumerate(inventory)],1e5*(lo-a),1e5*(hi-a))
    for j,site in enumerate(sites):
        idx=[i for i,r in enumerate(inventory) if r[2]==site]
        rule([(i,1) for i in idx]+[(n+j,-10)],-np.inf,0.)
        rule([(i,1.03*inventory[i][3]) for i in idx]+[(n+j,-5),(n+2+j,1)],0.,np.inf)
    a,b,v=zip(*entries)
    matrix=coo_matrix((v,(a,b)),shape=(len(lower),n+4)).tocsc()
    c=f.model.c
    sol=milp([c.BUY*r[3] for r in inventory]+[c.SITE]*2+[c.RESIDUAL]*2,
             integrality=[1]*(n+2)+[0,0],bounds=Bounds(0,[1]*(n+2)+[5,5]),
             constraints=LinearConstraint(matrix,lower,upper),
             options={'mip_rel_gap':0.,'time_limit':45})
    if sol.status!=0 or abs(sol.fun-sol.mip_dual_bound)>2e-6:
        raise ArithmeticError('no certificate')
    picked=[x for i,x in enumerate(inventory) if sol.x[i]>.5]
    f.model.mark(profile,picked,{})
    if abs(sol.fun+.99-f.model.cost(picked,0))>2.e-6:
        raise ArithmeticError('fees disagree')
    return sol.fun+.99


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for x in ('old312','old313','focus'):
        parser.add_argument(x,type=Path)
    args=parser.parse_args()
    expected=json.loads(args.focus.read_text(encoding='utf8'))
    for code in 'DCAB':
        v='313' if code=='D' else '312'
        with zipfile.ZipFile(args.old313 if code=='D' else args.old312) as z:
            for group in ['Res_ST','Cla_ST','Cla_Normal']:
                rows,_,_=f.s.read(z,v,code,group)
                for name,p in f.model.PROFILES.items():
                    if p['group']!=group:
                        continue
                    for label in ('watch','all'):
                        expect=expected[code][name][label]
                        cert=exact(f.pool(p,rows,label=='watch'),p)
                        if not expect['complete'] or abs(expect['cost']-cert)>2.e-6:
                            raise ArithmeticError('search mismatch')
                        print(code,name,label,round(cert,5),flush=True)
