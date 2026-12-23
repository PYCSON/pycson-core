"""Prices in USD mills and wear as exact fractions. No transaction methods."""
from mix import *
from dataclasses import replace
FX=F(99,100)
CARRY=1+F(5,100)*14/365
A=F(107017,100000)*CARRY
R=F(936341,1000000)*FX
FIX=F(35,100)*CARRY+FX
UP=math.floor((A-1)*10**6)
FALAK='M4A4 | Falak'
ARAB='The Arabesque Collection'
PIV=F('0.49465125799179077')
def old(x):return x.full.startswith(FALAK+' (') and abs(F(x.raw)-PIV)<F(1,10**7)
def safe(x,policy='one'):
    if any(isT(n)for n,l,h in O[x.tier,x.col]):return False
    if policy=='all':return True
    if policy=='away':return x.col!=ARAB
    if policy=='line':return unpack(x.full)[0]!=FALAK
    assert policy=='one'
    return not old(x)
def val(g,a,shock=0):
    return float(R*(10000-shock)/10000)*g-float(A)*a-float(FIX)-float((CARRY*F(1039,1000)-F(985,1000)*FX))*max(0,5-1.03*a)
def report(t,q):
    z=calc(t,q)
    gross=sum(x['p']*x['q'][q.rank]/1000 for x in z['out'])
    ask=sum(x.price for x in t)/1000
    return dict(label=z['label'],ask=ask,gross=gross,ev=val(gross,ask),extra=val(gross,ask,200),peak=max(x['p']*x['q'][q.rank]for x in z['out'])/1000/gross,
                out=z['out'],d={x.asset:[x.price,x.full,x.raw] for x in t})
def best(a,q,positive=False,shock=0,limit=95000):
    if len(a)<10:return dict(status='INSUFFICIENT',p=None,ub=None,n=len(a))
    r=solve(list(a.values()),q,up=UP,down=math.floor((1-R*(10000-shock)/10000)*1000000),guard=500,nodes=limit,positive=positive,regional_limit=40000)
    b=r['best']
    plan=report([a[x['asset']]for x in b['inputs']],q)if b else None
    return dict(status=r['status'],p=plan,ub=r['upper_usd']-float(FIX) if r['upper_usd'] is not None else None,n=len(a))
