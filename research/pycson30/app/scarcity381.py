"""Static, fully priced basket packing upper bound. Only discovery needs SciPy.
No private snapshots or network calls. Run from app with a local check37 file.
"""
from econ38 import Quotes, solve, replace, safe, math, F
from field38 import read, parse, Path

def oracle(pool,q,charges=None,**opts):
    rows=[replace(x,price=x.price+charges.get(i,0)) for i,x in pool.items()] if charges else list(pool.values())
    return solve(rows,q,down=49400,up=30000,guard=500,nodes=4000000,regional_limit=3000000,**opts)

def verify(pool,q,charges):
    # Each listing may appear at most once, positive margins only.
    if not all(i in pool and type(v) is int and v>=0 for i,v in charges.items()):
        raise ValueError('invalid nonnegative scarcity prices')
    r=oracle(pool,q,charges,positive=True)
    if r['status']!='NO_POSITIVE_PRICED':return None
    return sum(charges.values())*103/100000

def discover(pool,q,rounds=160,progress=None):
    import numpy as np
    from scipy.optimize import linprog
    import scipy.sparse as sp
    columns={};charges={}
    for j in range(rounds):
        r=oracle(pool,q,charges,positive=True)
        if progress:progress(j,len(charges),sum(charges.values())*.00103,r['upper_usd'])
        if r['status']=='NO_POSITIVE_PRICED':
            upper=verify(pool,q,charges)
            if upper is None:raise ArithmeticError('certificate did not replay')
            return dict(rounds=j,prices=charges,total=upper)
        if not r['best']:raise ArithmeticError('open pricing bound')
        ids=tuple(sorted(x['asset']for x in r['best']['inputs']))
        # Optimize restricted dual to suggest charges only. Round up to
        # integer mills and re-run the whole guarded search before reporting.
        val=r['best']['ev_usd']/.00103+sum(charges.get(i,0) for i in ids)
        if ids in columns:raise ArithmeticError('duplicate improving column')
        columns[ids]=val
        pos={x:t for t,x in enumerate(sorted(set().union(*columns)))}
        row=np.repeat(np.arange(len(columns)),10)
        col=[pos[i] for key in columns for i in key]
        mat=sp.csr_matrix((-np.ones(len(row)),(row,col)),shape=(len(columns),len(pos)))
        lp=linprog(np.ones(len(pos)),mat,-np.array(list(columns.values())),bounds=(0,None),method='highs')
        if not lp.success:raise ArithmeticError('restricted dual failed')
        charges={i:math.ceil(lp.x[t]+1e-8)for i,t in pos.items()if lp.x[t]>1e-9}
    raise ArithmeticError('column limit; no certificate')

def single_falak(pool,q):
    other={i:x for i,x in pool.items() if safe(x,'line')}
    if len(other)<10:raise ValueError('insufficient controls')
    out=[]
    for key in [None]+[i for i in pool if i not in other]:
        subset=other if key is None else {**other,key:replace(pool[key],locked=True)}
        z=oracle(subset,q)
        if z['status']=='NODE_LIMIT':raise ArithmeticError('incomplete bound')
        out.append(z['upper_usd'])
    return len(out)-1,max(v for v in out if v is not None)
