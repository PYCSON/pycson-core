"""No network. Static replenishment counterfactuals and cross-round inventory replay.
USD cents for the initial deposit. Exact path gates in units of 1e-11 USD.
"""
import math
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from fractions import Fraction as F
from econ38 import safe, Quotes, report
from field38 import read, session, when, stamp
from scarcity381 import oracle
from ledger36 import available

UNIT=10**11
CENT=UNIT//100
EXIT=.985*.99

@dataclass(frozen=True)
class Game:
    stake:int
    draws:tuple  # (weight out of 1800, platform proceeds in ticks)
    def __post_init__(self):
        if self.stake<=0 or not self.draws or sum(w for w,x in self.draws)!=1800 or any(w<=0 or x<0 for w,x in self.draws):
            raise ValueError('invalid payoff distribution')
    @property
    def margin(self):
        return sum(w*(x-self.stake) for w,x in self.draws)/(1800*UNIT)
    @property
    def minimum(self):
        return max(500,ceilcent(self.stake))
    def liquid(self):
        return min(x for w,x in self.draws)>=12*UNIT

def ceilcent(x):return (x+CENT-1)//CENT

def game(plan,rank=1,shock=0):
    if not 0<=shock<10000 or rank<0:raise ValueError('invalid shock or rank')
    ask=sum(v[0] for v in plan['d'].values())
    return Game(ask*103*10**6,tuple((round(o['p']*1800),o['q'][rank]*9506*(10000-shock)) for o in plan['out']))

def choose(pool,q,positive=False):
    if len(pool)<10:return None,'INSUFFICIENT'
    r=oracle(pool,q,positive=positive)
    if not r['best']:return None,r['status']
    z=report([pool[y['asset']] for y in r['best']['inputs']],q)
    if abs(game(z,q.rank).margin-r['best']['ev_usd'])>1e-8:raise ValueError('price discrepancy')
    return z,r['status']

def settled(k,change,rounds,delay=7):
    return (k*.985+change*.985-1)*.99-(1.039*k+.35)*(1+.05*(14+(rounds-1)*delay)/365)

def paths(g,cent,horizon,rho=1.,delay=7):
    """Stop on the first failed opportunity or insufficient balance. No top-up.
    Lost time for a failed follow-up is set to zero. Each step has the same law.
    """
    if not (0<=rho<=1 and 1<=horizon<=6 and delay>=7 and type(cent)is int and cent>=g.minimum):
        raise ValueError('invalid funding or horizon')
    if not g.liquid():raise ValueError('withdrawal floor could bind')
    live={cent*CENT:1.};reach=[];final=[]
    for j in range(1,horizon+1):
        reach.append(sum(live.values()))
        nxt=defaultdict(float)
        for balance,p in live.items():
            for w,v in g.draws:
                b=balance+v-g.stake
                a=p*w/1800
                more=rho if j<horizon and b>=g.stake else 0
                if more:nxt[b]+=a*more
                if more<1:final.append((settled(cent/100,(b-cent*CENT)/UNIT,j,delay),a*(1-more)))
        live=nxt
    final.sort()
    if abs(sum(p for _,p in final)-1)>1e-9:raise ArithmeticError('lost mass')
    def quantile(level):
        mass=0
        for x,p in final:
            mass+=p
            if mass+1e-13>=level:return x
        raise ArithmeticError('incomplete tail')
    ev=sum(x*p for x,p in final)
    check=settled(cent/100,g.margin*sum(reach),sum(reach),delay)
    if abs(check-ev)>1e-7:raise ArithmeticError('path EV check')
    return dict(net=ev,reach=reach,loss=sum(p for x,p in final if x<0),median=quantile(.5),
                p05=quantile(.05),mean=sum(reach),k=cent/100)

def frontier(g,horizon):
    """Enumerate the exact cent thresholds that unlock at least one new path."""
    if not 1<=horizon<=6 or not g.liquid():raise ValueError('horizon or floor')
    events=defaultdict(lambda:[0.]*horizon)
    events[g.minimum][0]=1.
    states={(0,g.minimum):1.}
    for j in range(1,horizon):
        nexts=defaultdict(float)
        for (delta,peak),prob in states.items():
            for weight,pr in g.draws:
                change=delta+pr-g.stake
                need=max(peak,ceilcent(g.stake-change))
                p=prob*weight/1800
                nexts[change,need]+=p
                events[need][j]+=p
        states=nexts
    reach=[0.]*horizon
    for cent,add in sorted(events.items()):
        reach=[a+b for a,b in zip(reach,add)]
        yield cent,reach

def optimum(g,horizon,rho=1.,delay=7):
    if not 0<=rho<=1:raise ValueError('rho')
    # Between two thresholds the probability of continuing is constant and
    # total fees strictly increase. Check only the left endpoint.
    def objective(row):
        cents,prob=row
        n=sum(rho**j*p for j,p in enumerate(prob))
        return settled(cents/100,g.margin*n,n,delay)
    row=max(frontier(g,horizon),key=objective)
    result=paths(g,row[0],horizon,rho,delay)
    if abs(result['net']-objective(row))>1e-7:raise ArithmeticError('threshold mismatch')
    return result

def threshold(g,horizon,delay=7):
    # For each cent threshold the terms after the first have the same sign.
    # If entry alone loses, only positive incremental terms can cross zero.
    curves=list(frontier(g,horizon))
    def ok(rho):
        for cents,prob in curves:
            n=sum(rho**j*p for j,p in enumerate(prob))
            if settled(cents/100,g.margin*n,n,delay)>=0:return True
        return False
    if ok(0):return 0.
    if not ok(1):return None
    lo,hi=0.,1.
    for _ in range(44):
        m=(lo+hi)/2
        if ok(m):hi=m
        else:lo=m
    return hi

def tags(plan,pool,q):
    from econ38 import outputs
    t=[pool[i]for i in plan['d']]
    m=sum(x.w for x in t)/10
    return {q.fits(n,w)[q.rank]['tag'] for c in {x.col for x in t} for n,w in outputs(t[0].tier,c,t[0].st,m)}

def ladder(pool,b,protect=True,rank=1,limit=4):
    """Greedy stress. Preserve capacity of the selected rank for EVERY possible outcome."""
    used=set();hold=Counter();log=[]
    for _ in range(limit):
        a={i:x for i,x in pool.items() if i not in used}
        q=Quotes(available(b,hold),rank,False)
        v,status=choose(a,q)
        if v is None:log.append((status,None));break
        value=game(v,rank).margin
        log.append((status,value))
        if value<=0:break
        used.update(v['d'])
        if protect:hold.update(tags(v,a,q))
    return log

def history(data):
    """Within one cumulative file only. No combining anonymous keys between files."""
    if data['mode']!='Cla_Normal':raise ValueError('expected ordinary Classified')
    used=set();hold=Counter();seen=set();rows=[];pending=None
    for s,a in session(data):
        p={i:x for i,x in a.items() if safe(x,'one') and i not in used}
        q=Quotes(available(s['books'],hold),1,False)
        ok=False;new=0;ev=None
        if pending:
            ids,previous,first=pending
            gap=(stamp(s['end'])-stamp(previous)).total_seconds()
            if 0<gap<=1800 and all(i in p for i in ids):
                from engine import evaluate
                ten=[p[i] for i in ids]
                if evaluate(ten,q):
                    v=report(ten,q);ev=game(v).margin
                    if ev>0:
                        ok=True;new=first;used.update(ids);hold.update(tags(v,p,q))
                        for i in ids:del p[i]
                        q=Quotes(available(s['books'],hold),1,False)
        v,status=choose(p,q,True)
        pending=(tuple(v['d']),s['end'],len(set(v['d'])-seen) if seen else 0) if v else None
        rows.append(dict(end=when(s['end']),first_seen=len(set(a)-seen) if seen else None,
                         prior_check=ev,confirmed=ok,new_in_confirmed=new,status=status,
                         nomination=game(v).margin if v else None,spent=len(used)))
        seen.update(a)
    return rows


def second_paths(pool,books,capital_floor):
    """Consume one unit for the realized sale, then recompute on disjoint materials.
    Floor is a proven lower bound for any positive next basket in the residual pool.
    A question mark denotes an unresolved budget-constrained case.
    """
    from econ38 import outputs
    q=Quotes(books,1,False)
    v,status=choose(pool,q)
    if status!='OPTIMAL_PRICED':raise ValueError('first search incomplete')
    g=game(v);cash0=g.minimum*CENT
    ten=[pool[i] for i in v['d']];avg=sum(x.w for x in ten)/10
    remaining={i:x for i,x in pool.items() if i not in v['d']}
    result=[]
    for c in sorted({x.col for x in ten}):
        for n,w in outputs(ten[0].tier,c,ten[0].st,avg):
            sale=q.fits(n,w)[1];cash=cash0-g.stake+sale['price']*9506*10000
            books2=available(books,Counter([sale['tag']]))
            b,st=choose(remaining,Quotes(books2,1,False))
            if st!='OPTIMAL_PRICED':raise ValueError('second search incomplete')
            g2=game(b)
            if g2.margin<=0:state='negative'
            elif cash>=g2.stake:state='funded'
            elif F(cash,UNIT)<F(str(capital_floor)):state='short'
            else:state='?'
            result.append(dict(name=n,prob=sum(t.col==c for t in ten)/10/len(list(outputs(ten[0].tier,c,ten[0].st,avg))),
                 cash=cash/UNIT,margin=g2.margin,spend=g2.stake/UNIT,state=state))
    return result

if __name__=='__main__':
    import sys,json
    data=read(Path(sys.argv[1]))
    print(json.dumps(history(data),ensure_ascii=False,indent=2))
