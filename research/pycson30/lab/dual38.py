"""Optional SciPy finds candidate penalties; exact integer verification is in certify38."""
from batch38 import *
from scipy.optimize import linprog
from scipy.sparse import coo_matrix
import numpy as np
def fit(s):
    raw=get('W_'+s);a=material(raw['d']);idx={x:i for i,x in enumerate(a)}
    n=len(a);W=raw['w'];r=[];c=[];v=[];b=[]
    for j,(l,h,_,seq)in enumerate(W):
        l=float(F(l))/10;h=float(F(h))/10
        for i,val in seq:
            w=float(a[i].w);r.extend([len(b)]*3);c.extend([idx[i],n+2*j,n+2*j+1]);v.extend([-1,(w-l),(h-w)]);b.append(-val)
    res=linprog([1]*n+[0]*(2*len(W)),A_ub=coo_matrix((v,(r,c)),shape=(len(b),n+2*len(W))),b_ub=b,method='highs',options={'dual_feasibility_tolerance':1e-9,'primal_feasibility_tolerance':1e-9})
    assert res.success
    y={i:float(res.x[j])for i,j in idx.items()if res.x[j]>1e-12}
    print(s,'LP',res.fun,len(y),flush=True)
    dump('lp_'+s,y)
if __name__=='__main__':
    for s in reversed(STEMS):
        for _ in range(200):
            if (LAB/('greedy_'+s+'.gz')).exists():break
            time.sleep(1)
        fit(s)
