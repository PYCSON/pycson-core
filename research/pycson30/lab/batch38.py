from stress38 import *
from collections import defaultdict
from itertools import combinations
import bisect
STEMS=['replay_market','replay_future','replay_last','market','later']
def full(v,slip=0,fx=0,apr=0,days=14,fee=.02,wire=1.):
    # Exact independence assumption only across separate contracts, not across samples.
    assert v
    assert len(set(x['n']for p in v for x in p['out']))==sum(len(p['out']) for p in v)
    k=sum(p['ask'] for p in v)*1.03
    take=max(5,k);deposit=take*1.039+.35;due=deposit*(1+apr*days/365)
    selling=.97*(1-fee)*(1-slip)
    rate=selling*.985*(1-fx)
    const=(take-k)*.985*(1-fx)-wire*(1-fx)-due
    gross=sum(p['gross']for p in v)
    ev=gross*rate+const
    d={0:1.0};peaks=[]
    for p in v:
        row=defaultdict(float)
        for x in p['out']:
            assert x['q'][0]>0;row[x['q'][0]]+=x['p']
            peaks.append([x['q'][0]*x['p']/1000,x['n']])
        assert abs(sum(row.values())-1)<1e-7
        tmp=defaultdict(float)
        for vv,w in d.items():
            for j,pr in row.items():tmp[vv+j]+=w*pr
        d=tmp
    assert abs(sum(d.values())-1)<1e-7
    assert abs(sum(v*w for v,w in d.items())/1000-gross)<1e-6
    def ret(n):return n*.001*rate+const
    win=sum(w for n,w in d.items() if ret(n)>1e-9)
    leave=sum(w for n,w in d.items() if take-k+n*.001*selling>=12)
    peak=sorted(peaks,reverse=True);avg=0;med=None
    for n in sorted(d):
        avg+=d[n]
        if avg>=.5-1e-10:med=ret(n);break
    return dict(k=k,debit=deposit,due=due,gross=gross,expected=ev,win=win,exit=leave,
        low=ret(min(d)),high=ret(max(d)),median=med,peak=peak[0][0]/gross,
        roi=ev/deposit,buffer=ev/(rate*gross),worst10=ev-peak[0][0]*rate*.10)
def rules(x):
    p=plans(x);q=list(p.values())
    a=full(q);b=full(q,fx=.01,apr=.05);c=full(q,fx=.01,apr=.05,slip=.02)
    assert abs(a['expected']-(sum(v['score']for v in q)-1.35))<1e-6
    # Pricing a stronger, refitted model. Sum independent upper bounds over mutually exclusive tiers.
    bounds=[]
    for j in range(2):
        weights={g:get('stress_'+x+'_'+g)[j] for g in p}
        assert all(w['ub']+1e-7>=w['lb'] for w in weights.values())
        bounds.append(dict(upper=sum(w['ub']for w in weights.values())-FULLFIX,lower=sum(w['lb']for w in weights.values())-FULLFIX,
                           groups=[k for k,w in weights.items()if w['lb']>0]))
    single=max(v['score']for v in q)-1.35
    return dict(groups={g:v['score']for g,v in p.items()},solo=single,base=a,real=b,stress=c,refit=bounds)
def hold():
    t=get('prior_later');rows={}
    for g,z in plans('market').items():
        b=t['forward'][g];share=len(set(t['prior'][g].values()) & set(row[0]for row in b.values()))
        price=sum(x[2]for x in b.values())/1000 if len(b)==10 else None
        fresh=get('later')['top'];gross=sum(o['p']*fresh.get(o['n'],0)/1000 for o in z['out'])
        assert all(o['n']in fresh for o in z['out'])
        rows[g]=dict(share=share,present=len(b),ask=price,gross=gross,
                   val=gross*NET-price*1.07017 if price else None,prior=z['score'])
    return rows
def run():
    arr=[rules(k) for k in STEMS]
    for name,r in zip(STEMS,arr):
        print(name,*[round(r['base'][k],6)for k in ('expected','win','median','low','buffer','worst10')],[(round(x['lower'],6),round(x['upper'],6))for x in r['refit']])
    dump('batches',dict(points=arr,hold=hold()))
if __name__=='__main__':run()
