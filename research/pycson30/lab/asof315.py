"""Independent offline oracle for the four-series 3.15.4 desk.
Private inputs: a complete W-only pulse and arrays of dated sales.
Outputs carry no unit prices, IDs, dates of private fills or raw floats.
"""
import json
import sys
from collections import Counter
from datetime import date
from decimal import Decimal
from pathlib import Path
import numpy as np
from scipy.optimize import milp, Bounds, LinearConstraint

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
import desk315 as desk
p,e=desk.p,desk.e


def chronology(data,sales):
    rows,buyers,known,day=desk.checked(data)
    if data['market_calls']:
        raise ValueError('single wallet comparison')
    offers=e.merge(rows)
    samples={}
    for name,raw,usd,source,sold in sales:
        age=(day-date.fromisoformat(sold)).days
        if name not in p.P['inputs'] or source!='CSFloat' or not 1<=age<=6:
            continue
        f=Decimal(raw)
        err=float(Decimal(1).scaleb(f.as_tuple().exponent))/2
        if not 0 < err <= .000005:
            raise ValueError('insufficient wear precision')
        x=e.item(p.P,[name,'Market',float(raw),usd])
        a,b=p.P['inputs'][name][1:]
        span=(err+abs(x.raw-float(raw)))/(b-a)
        samples[name,raw,usd,sold]=x,age,span
    return offers,list(samples.values()),buyers,known


def study(data,sales):
    offers,history,book,known=chronology(data,sales)
    ready=desk.Desk(offers,book,data['extra'])
    base=ready.fit()
    n=len(offers)
    items=list(offers)+[x for x,age,err in history]
    count=len(items)
    c=np.array([x.price*desk.BUY for x in offers]+[
        x.price/1000*1.02*(e.CARRY+.05*age/365) for x,age,err in history])
    floats=np.array([x.norm/e.UNIT for x in items])
    err=np.array([0.]*n+[err for x,age,err in history])
    ticks=np.array([0.]*n+[1.]*len(history))
    pools={g:np.array([p.group_of(x)==g for x in items]) for g in desk.ORDER}
    conflicts=[]
    for j in range(n,count):
        for i in range(j):
            if items[i].skin==items[j].skin and abs(floats[j]-floats[i])<=err[i]+err[j]+1e-12:
                row=np.zeros(count)
                row[[i,j]]=1.
                conflicts.append(row)
    # Integer selection plus one continuous wallet-shortfall variable.
    # For a fixed count of past purchases the wallet fee is constant.
    mat=np.array(list(pools.values())+[ticks,(floats-err)*1e4,(floats+err)*1e4]+conflicts)
    mat=np.column_stack([mat,np.zeros(len(mat))])
    mat=np.vstack([mat,np.r_[[x.price/1000 for x in offers],np.zeros(len(history)),1.]])
    bounds=Bounds(0,np.r_[np.ones(count),5.])
    obj=np.r_[c,e.BUY-.985*.99]
    slots=np.r_[np.ones(count),0.]
    # Lower bounds indexed by collection count and tilted wear.
    slopes=np.array(desk.SL)/1000*e.BUY
    costs=c+slopes[:,None]*floats+abs(slopes[:,None])*err
    prefix={g:np.column_stack([np.zeros(len(slopes)),
        np.sort(costs[:,pools[g]],axis=1)[:,:10].cumsum(axis=1)]) for g in pools}
    joint=[]
    for mix,w,inc,cap,(lo,hi),outcomes in ready.routes:
        if any(n>=prefix[g].shape[1] for g,n in mix.items()):
            continue
        low,high=lo/e.UNIT,hi/e.UNIT
        lb=max(sum(prefix[g][:,n] for g,n in mix.items())-slopes*np.where(slopes>=0,high,low))
        joint.append((float(lb),mix,inc,cap,low,high))
    result=[]
    for k in range(11):
        fixed=e.SITE if k<10 else 0.
        best=[None,None]
        solves=0
        for lb,mix,inc,cap,low,high in sorted(joint,key=lambda z:z[0]-z[3][1]):
            if all(b and cap[j]-lb-fixed<b['margin']-1e-7 for j,b in enumerate(best)):
                continue
            if sum(min(mix[g],int(pools[g][n:].sum())) for g in pools)<k:
                continue
            quota=[mix[g] for g in pools]+[k]
            lo=quota+[low*1e4,-np.inf]+[0.]*len(conflicts)+[5. if k<10 else 0.]
            hi=quota+[np.inf,high*1e4-1e-5]+[1.]*len(conflicts)+[np.inf]
            z=milp(obj,integrality=slots,bounds=bounds,constraints=LinearConstraint(mat,lo,hi),
                   options={'mip_rel_gap':0.})
            solves+=1
            if z.status==2:
                continue
            if not z.success or abs(z.fun-z.mip_dual_bound)>1e-6:
                raise ArithmeticError('solver gap')
            ix=np.flatnonzero(z.x[:-1]>.5)
            cost=desk.bill(sum(items[i].price for i in ix if i<n))+sum(c[i] for i in ix if i>=n)
            if (len(ix)!=10 or sum(ix>=n)!=k or abs(cost-z.fun-fixed)>1e-6
                or any(row[ix].sum()>1 for row in conflicts)
                or any(sum(pools[g][ix])!=mix[g] for g in pools)
                or sum((floats-err)[ix])<low-1e-9 or sum((floats+err)[ix])>=high):
                raise ArithmeticError('invalid optimum')
            for j in range(2):
                if not best[j] or best[j]['margin']<cap[j]-cost:
                    best[j]=dict(mix=desk.code(mix),cost=float(cost+data['extra']),
                                 margin=float(cap[j]-cost),net=[float(v-cost-data['extra']) for v in inc],
                                 past=dict(Counter(items[i].skin for i in ix if i>=n)))
        result.append(dict(substitutions=k,q3=best[0],q4=best[1],solves=solves))
    for j,key in enumerate(('q3','q4')):
        if abs(result[0][key]['margin']-base[j]['margin'])>1e-6:
            raise ArithmeticError('desktop vs oracle mismatch')
    def summary(row):
        return {k:row[k] for k in ('mix','cost','net','margin','risk4','mean')}
    return dict(offers=n,usable_sales=len(history),titles=len({x.skin for x,_,_ in history}),
                overlapping=len(conflicts),order_routes=len(ready.routes),
                buyer_routes=len(desk.Desk(offers,known).routes),
                focus={m:summary(ready.fit(only=m)[1]) for m in ('1612','0703')},
                outcomes=result)


if __name__=='__main__':
    def read(path):
        return json.loads(Path(path).read_text(encoding='utf-8-sig'))
    print(json.dumps(study(read(sys.argv[1]),sum((read(z) for z in sys.argv[2:]),[])),
                     ensure_ascii=False,indent=2,allow_nan=False))
