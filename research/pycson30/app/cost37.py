"""Trade-up economics. USD. Offline only. No repeated funding charge per turn."""
from ledger36 import *
from dataclasses import dataclass
from functools import lru_cache

# up and haircut in parts per million. rank=1 drops the highest matching order.
MODELS={'bank':(70170,63659,1),'face':(0,20000,1), 'app':(30000,20000,1),'off':(30000,60000,1),
        'exit':(30000,34700,1),'old':(30000,63659,1),'third':(30000,20000,2),
        'guard':(30000,49400,1)}
def econ(ten,q):
    if len(ten)!=10 or evaluate(ten,q) is None:return None
    p=calc(ten,q)
    def amounts(j):return [o['p']*(o['q']+[0]*4)[j]/1000 for o in p['out']]
    g=[sum(amounts(j)) for j in range(4)]
    u=sum(x.price for x in ten)/1000
    r={k:g[j]*(1-d/1e6)-u*(1+a/1e6)for k,(a,d,j)in MODELS.items()}
    any1=g[1]-max(x-y for x,y in zip(amounts(1),amounts(2)))
    return dict(label=p['label'],ids=p['ids'],ask=u,g=g,ev=r,wear=p['m'],margin=p['margin'],
        any1=any1*.98-u*1.03,blackout=(g[1]-max(amounts(1)))*.98-u*1.03,
        tec=p['tec'],peak=max(amounts(1))/g[1],pout=p['out'],
        loss=sum(o['p']for o in p['out'] if o['q'][1]*.98/1000<u*1.03),
        prices=[(o['p'],o['q'][1]/1000) for o in p['out']])
def optimize(a,b,k='app',nodes=65000,only=True):
    pool=[x for x in a.values() if not only or independent(x)]
    base=dict(size=len(pool),plan=None,status='INSUFFICIENT',bound=None)
    if len(pool)<10:return base
    up,down,idx=MODELS[k];q=Quotes(b,idx,False)
    res=solve(pool,q,up=up,down=down,guard=500,nodes=nodes,branch_at=0)
    base.update(status=res['status'],bound=res.get('upper_usd'))
    if res.get('best'):
        ten=[a[x['asset']]for x in res['best']['inputs']]
        v=econ(ten,q)
        assert v and (not only or not v['tec']) and abs(v['ev'][k]-res['best']['ev_usd'])<1e-8
        base.update(plan=v)
    return base
@dataclass(frozen=True)
class Fees:
    # rates on credited principal K and withdrawal. Fixed charges in USD.
    sale:float=.02
    buy:float=.03
    slip:float=0.
    deposit:float=.039
    dfix:float=.35
    withdraw:float=.015
    wfix:float=1.
    fx:float=0.
    minin:float=5.
    minout:float=12.
    annual:float=0.
    other:float=0.
    def __post_init__(self):
        require(all(math.isfinite(v) and v>=0 for v in vars(self).values()) and
                max(self.sale,self.slip,self.withdraw,self.fx)<1,'fees')
    def net(self):return (1-self.sale)*(1-self.slip)
    def cash(self,value):return (value*(1-self.withdraw)-self.wfix)*(1-self.fx)
    def debit(self,k):return k*(1+self.deposit)+self.dfix
    def toll(self,k,days):return self.debit(k)*self.annual*days/365
def budget(v,k,n,f=Fees(),days=None):
    """Constant stake, no compounding. Assumes all n attempts funded at the time needed."""
    require(math.isfinite(k) and k>=0 and type(n)==int and 1<=n<=100000,'budget')
    days=7*n+7 if days is None else days
    require(days>=0 and math.isfinite(days),'days')
    u=v['ask']*(1+f.buy)+f.other
    m=v['g'][1]*f.net()-u
    end=k+n*m
    drag=f.debit(k)+f.toll(k,days)-f.cash(k)
    ev=f.cash(end)-f.debit(k)-f.toll(k,days)
    delta=(1-f.withdraw)*(1-f.fx)
    return dict(cost=u,loop=m,cash=ev,principal=k,end=end,days=days,drag=drag,required=drag/(n*delta),
        pricecap=(v['g'][1]*f.net()-f.other-drag/(n*delta))/(1+f.buy),
        funded=k>=max(f.minin,u),threshold=end>=f.minout,lock=k>=u*n)
def paths(v,k,n,f=Fees(),reuse=True):
    """Exact finite state recursion on nanos rounded to 1e-9 USD. No refill from outside.
    Unfunded paths stop. End-of-horizon cash-out only for eligible balances.
    One hypothetical independent draw per 7 days; same price ladder, no draw reversal.
    """
    require(1<=n<=60 and 0<=k<=1e9,'limit')
    M=10**9; cost=round((v['ask']*(1+f.buy)+f.other)*M);cap=round(k*M)
    require(cap>=max(cost,round(f.minin*M)),'funding')
    gains=defaultdict(float)
    for p,x in v['prices']:gains[round(x*f.net()*M)-cost]+=p
    assert abs(sum(gains.values())-1)<1e-8
    live={cap:1.};dead=defaultdict(float);done=0.
    for j in range(n):
        nxt=defaultdict(float)
        for cash0,p in live.items():
            if cash0<cost or (not reuse and cap<(j+1)*cost):
                dead[cash0]+=p;continue
            done+=p
            for gain,w in gains.items():nxt[cash0+gain]+=p*w
            if len(nxt)+len(dead)>250000:raise ValueError('state limit')
        live=nxt
    pfinish=sum(live.values())
    for x,w in live.items():dead[x]+=w
    assert abs(sum(dead.values())-1)<1e-6
    ok=win=accessible=locked=0.
    for raw,p in dead.items():
        x=raw/M
        if x>=f.minout and f.cash(x)>0:
            ok+=p;accessible+=p*f.cash(x)
            if f.cash(x)>f.debit(k)+f.toll(k,7*n+7):win+=p
        else:locked+=p*x
    return dict(finish=pfinish,completed=done,can_exit=ok,cash_win=win,
       cash_available_ev=accessible-f.debit(k)-f.toll(k,7*n+7),residual=locked,
       mean_balance=sum(i/M*p for i,p in dead.items()),states=len(dead))
def full(v,f=Fees(slip=.03)):
    if not v:return None
    cost=v['ask']*(1+f.buy)+f.other
    return budget(v,max(f.minin,cost),1,f)
def guarded_cash(v):
    if v is None:return None
    z=full(v);k=z['principal']
    if not z['funded']:return None
    f=Fees(slip=.03)
    if any(k-z['cost']+x*f.net()<f.minout for p,x in v['prices'] if p>0):return None
    return z['cash']
