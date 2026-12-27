"""A separate price panel. No union with earlier listings and no carry-over stock."""
from collections import Counter
import json
from pathlib import Path
import sys
import numpy as np
from scipy.optimize import milp,Bounds,LinearConstraint
import capacity315 as c
v,i,s,g=c.v,c.i,c.s,c.gate


def fixed(seq,book):
    # Permit any choice inside each exact material title. Protect both ends
    # of the mean with display uncertainty at every selected item.
    needs = {g.title(n,k):count for (n,k,count) in [
        ('Five-SeveN | Fowl Play',2,1),('Five-SeveN | Fowl Play',3,1),
        ('P90 | Shallow Grave',2,3),('Dual Berettas | Melondrama',2,3),
        ('XM1014 | XOXO',2,2)]}
    mix={g.D:3,g.G:3,'Breakout':2,'Snakebite':2}
    seq=[x for x in seq if x.title in needs]
    if not seq or any(x.venue!='proxy' or x.marked for x in seq):
        return None
    p=dict(allocation=mix,outputs=v.f.pulse.P['outputs'])
    z=g.marks(p,book,0.,0.)
    if z['cap4'] is None or z['peak']>.45 or z['floor']<12:
        return None
    low,high=g.e.target.limits(p)
    lo=list(needs.values())+[10*low,-np.inf]
    hi=list(needs.values())+[np.inf,10*high-1e-8]
    mat=np.array([[x.title==n for x in seq] for n in needs]+[
        [x.wear-x.uncertainty for x in seq],[x.wear+x.uncertainty for x in seq]])
    results=[]
    for fowl,eight in [(0,0),(.2,0),(.2,.04),(.2,.06)]:
        prices=[x.face*s.HOLD*(1-(fowl if x.group=='Breakout' else eight)) for x in seq]
        ans=milp(prices,integrality=1,bounds=Bounds(0,1),
                 constraints=LinearConstraint(mat,lo,hi),options={'mip_rel_gap':0.0})
        if ans.status==2:
            return None
        if not ans.success:
            raise ArithmeticError('solver')
        picks=[x for x,y in zip(seq,ans.x) if y>.5]
        a=sum(x.face_usd for x in picks if x.group=='Breakout')
        b=sum(x.face*s.HOLD for x in picks if x.group!='Breakout')
        mu=sum(x.wear for x in picks)/10
        err=sum(x.uncertainty for x in picks)/10
        if (Counter(x.title for x in picks)!=needs or mu-err<low or mu+err>=high
                or list(s.conflicts(picks)) or abs(b*(1-eight)+a*1.02*s.HOLD*(1-fowl)-ans.fun)>1e-6):
            raise ArithmeticError('audit')
        results.append(dict(fowl_cut=fowl,eight_cut=eight,face=a,eight=b,spend=ans.fun,
            income=z['net'],net=[q-ans.fun if q is not None else None for q in z['net']],
            limits=[(z[k]-b*(1-eight))/(1.02*s.HOLD) for k in ('cap3','cap4')],
            sources=dict(Counter(x.source for x in picks)),mean=mu,room=min(mu-err-low,high-mu-err)))
    return results


def report(base,schema,book,asks,exits):
    gr={x.name:x.group for x in base}
    raw=v.intake(asks,gr,schema,{'LIS','Land'})
    seq,stats=i.unique_to(raw,[])
    bb=v.rank_sites(v.merge(exits))
    output=dict(status='separate_asks_prior_exit_assumptions',counts=stats,
                titles=len({x.title for x in seq}),fixed3322=fixed(seq,book),routes={})
    for code in g.ROUTES:
        p=g.profile(code)
        z=v.search(seq,bb,3,forced=p['allocation'],titles=p['outputs'])
        output['routes'][code]=None if not z else dict(full=z,stress=c.minimum_exit(z,bb,.01,.35))
    return output


if __name__=='__main__':
    panel=json.loads(Path(sys.argv.pop()).read_text(encoding='utf-8-sig'))
    _,schema,book,base,*_=i.inputs()
    print(json.dumps(report(base,schema,book,panel['cash'],panel['exits']),
                     ensure_ascii=False,indent=2,allow_nan=False))
