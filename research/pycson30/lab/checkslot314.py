"""Independent joint integer verification of a domestic Falak tick and its next cent.
No preselection of mixes or venue. Optimistically relax the lower wear bound,
then require the optimal witness itself to clear it. Offline historical data only.
"""
from collections import Counter,defaultdict
from decimal import Decimal,ROUND_CEILING
import argparse
import json
import math
import struct
import numpy as np
from scipy.optimize import milp, LinearConstraint, Bounds
from scipy.sparse import coo_matrix
from full_depth314 import panel
from verify_depth314 import prune
import core314 as c


def solve(src,book,sig,mode,wear,yuan):
    active='FMZA' if mode=='four' else 'FMZAKH'
    assert all(len(book[s+str(i)])==3 and book[s+str(i)][2]*.9506*.98>=12 for s in active for i in (0,1))
    killed={i for i,(name,w) in sig.items() if name.startswith('M4A4 | Falak (') and struct.pack('f',w)==struct.pack('f',wear)}
    items=prune([(s,i,v,p,math.ceil(w*1e9)/1e9) for s,i,v,p,w in src if i not in killed],dict.fromkeys(active,6))
    price=float((Decimal(str(yuan))/Decimal(str(c.FX))).quantize(Decimal('0.000001'),rounding=ROUND_CEILING))
    items.append(('F','new','X',price,math.ceil(struct.unpack('f',struct.pack('f',wear))[0]*1e9)/1e9))
    n=len(items);venues=sorted(set(i[2] for i in items));h=len(venues)
    dim=n+2*h+1
    cost=np.zeros(dim);cost[:n]=[c.BUY*r[3] for r in items]
    cost[n:n+h]=c.SITE;cost[n+h:-1]=c.RESIDUAL
    constraints=[];lo=[];hi=[]
    def add(terms,a=-math.inf,b=math.inf):
        constraints.extend((len(lo),j,v) for j,v in terms if v)
        lo.append(a);hi.append(b)
    add([(n-1,1)],1,1)
    add([(j,1) for j in range(n)],10,10)
    add([(j,x[4]) for j,x in enumerate(items)],b=3.795)
    by_id=defaultdict(list)
    for j,x in enumerate(items):by_id[x[1]].append((j,1))
    for js in by_id.values():
        if len(js)>1:add(js,b=1)
    for u,v in enumerate(venues):
        js=[j for j,x in enumerate(items) if x[2]==v]
        add([(j,1) for j in js]+[(n+u,-10)],b=0)
        add([(j,1.03*items[j][3]) for j in js]+[(n+u,-5),(n+h+u,1)],a=0)
    revenue=[]
    for rank in (1,2):
        rev=np.zeros(dim)
        rev[:n]=[sum(book[r[0]+str(i)][rank] for i in (0,1))*c.SELL/20 for r in items]
        revenue.append(rev)
        z=rev-cost;z[-1]=-1
        add(list(enumerate(z)),a=.99+(rank==1))
    for s in active:
        ids=[j for j,x in enumerate(items) if x[0]==s]
        add([(j,1) for j in ids],b=6)
        amt=max(book[s+str(i)][2] for i in (0,1))*c.SELL/20
        cap=.45*revenue[-1]
        cap[ids]-=amt
        add(list(enumerate(cap)),a=0)
    row,col,vals=zip(*constraints)
    mat=coo_matrix((vals,(row,col)),shape=(len(lo),dim)).tocsc()
    goal=np.zeros(dim);goal[-1]=-1
    ans=milp(goal,integrality=[1]*(n+h)+[0]*(h+1),
             bounds=Bounds([0]*(dim-1)+[-np.inf],[1]*(n+h)+[5]*h+[np.inf]),
             constraints=LinearConstraint(mat,lo,hi),options={'mip_rel_gap':0.,'time_limit':35})
    assert ans.status==0 and ans.mip_gap<1e-6
    chosen=[x for j,x in enumerate(items) if ans.x[j]>.5]
    assert len(set(x[1] for x in chosen))==len(chosen)==10 and chosen[-1][1]=='new'
    counts=Counter(x[0] for x in chosen)
    low=.2316 if counts['A'] else .215 if counts['H'] else .1905
    assert low<=sum(x[4] for x in chosen)/10<.3795
    return -ans.fun,-ans.mip_dual_bound


if __name__=='__main__':
    app=argparse.ArgumentParser()
    app.add_argument('archive312');app.add_argument('archive313');app.add_argument('summary')
    app.add_argument('--wear',type=float,required=True)
    args=app.parse_args()
    result={}
    with open(args.summary) as f:cases=json.load(f)
    for code in 'ABCD':
        data=panel(args.archive313,'313',code) if code=='D' else panel(args.archive312,'312',code)
        for mode,group in cases[code].items():
            y=group[f'F_{args.wear:.6f}_X']['price']
            a,_=solve(*data,mode,args.wear,y)
            _,b=solve(*data,mode,args.wear,round(y+.01,2))
            assert a>1e-6 and b< -1e-6
            result[code+'_'+mode]=dict(yuan=y,margin=a,next_cent_upper=b)
    print(json.dumps(result,indent=2))
