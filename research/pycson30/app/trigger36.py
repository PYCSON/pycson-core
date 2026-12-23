"""Time-ordered trigger evaluation. A reserve must survive and its cost is refreshed."""
from reverse36 import *
def transitions(prev,a,seen):
    status={}
    for i,x in a.items():
        y=prev.get(i)
        if not y:status[i]='back' if i in seen else 'new'
        elif y.price>x.price:status[i]='cut'
    return status

def mark(ids,a,q):
    if len(ids)!=10 or len(set(ids))<10 or any(i not in a for i in ids):return
    t=[a[i]for i in ids]
    if not evaluate(t,q):return
    x=liquidity(t,q)
    p={k:x[k]for k in ('label','ev','peak_fraction','tec0','cost','win','r3','primary','combined','zero1','margin','ids')}
    p['clean']=all(not isT(o['n'])for o in x['out'])
    p['safe']=min(x['combined'],x['any1'],x['r3'])
    return p

def scan(signals,a,b,status,blocked=(),stop_after=25000,seconds=None):
    q=Quotes(b,1,False)
    changed=defaultdict(list)
    for i,s in status.items():
        if i in a and i not in blocked:changed[a[i].col].append(a[i])
    for c,v in changed.items():v.sort(key=lambda x:(x.price,x.w,int(x.asset)))
    data={};fired=0;lost=0;count=0;stop=False;passed=set();clock=time.monotonic()
    for z in signals:
        if stop:break
        if seconds and time.monotonic()-clock>seconds:stop=True;break
        g=z['open']
        if any(c not in changed for c in g):continue
        if len(g)==2 and g[0]==g[1] and len(changed[g[0]])<2:continue
        if sum(changed[c][0].price for c in g)>z['budget']:continue
        if any(i not in a or i in blocked for i in z['lock']):lost+=1;continue
        lo=F(z['low']);hi=F(z['high'])
        def hits():
            for x in changed[g[0]]:
                if x.price>z['budget']:break
                if x.asset in z['lock']:continue
                if len(g)==1:
                    if lo<=x.w<=hi:yield (x.asset,)
                else:
                    for y in changed[g[1]]:
                        if y.price+x.price>z['budget']:break
                        if g[0]==g[1] and int(x.asset)>=int(y.asset):continue
                        if y.asset not in z['lock'] and lo<=x.w+y.w<=hi:yield (x.asset,y.asset)
        for new in hits():
            fired+=1
            ids=tuple(sorted(z['lock']+list(new),key=int))
            if ids in passed:continue
            if count>=stop_after or (seconds and time.monotonic()-clock>seconds):stop=True;break
            count+=1;passed.add(ids)
            p=mark(ids,a,q)
            if p and p['safe']>1e-9:
                p.update(event=sorted(status[i]for i in new),changed=new)
                data[ids]=p
    good=sorted(data.values(),key=lambda p:(-p['safe'],p['peak_fraction'],p['ids']))
    return good,dict(fired=fired,missing_lock=lost,tested=count,complete=not stop,accepted=len(good),profiles=len({p['label']for p in good}),clean=sum(p['clean']for p in good),balanced=sum(p['peak_fraction']<=.5+1e-12 for p in good),cent=sum(p['safe']>=.01-1e-12 for p in good),clear=sum(qualifies(p)for p in good))
def qualifies(p):
    return p is not None and p['peak_fraction']<=.5+1e-12 and p['safe']>=.01-1e-12

def description(ps):
    record={}
    for label,subset in [('overall',ps),('balanced',[p for p in ps if p['share']<=.50]),('clean',[p for p in ps if p['clean']])]:
        a=sorted(subset,key=lambda x:-x['budget'])
        record[label]=dict(n=len(a),alarms=sum(p['goal']>=len(p['open'])for p in a),best=a[0]if a else None)
    return record
