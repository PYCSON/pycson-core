"""Exact integer support-line bounds for loss of one outcome. No transaction paths."""
from prepare import *
from bisect import insort
from collections import Counter
import heapq
R=842707
UNIT=100*Y
def compile_region(a,q,l,h,ids,R=842707):
    xs=sorted([a[i]for i in ids],key=lambda x:(x.price,int(x.asset)))
    if len(xs)<10:return
    t=xs[0].tier;st=xs[0].st
    col=[x.col for x in xs]
    assert len(col)==len(set(x.asset for x in xs))
    high={};unit={};tec={}
    for c in set(col):
        ns=list(outputs(t,c,st,l/10))
        gross=[q.quote(n,v)*(180//len(ns))*R for n,v in ns]
        high[c]=max(gross)
        unit[c]=sum(gross)
        tec[c]=sum(g for g,(n,v)in zip(gross,ns) if isT(n))
    den=math.lcm(l.denominator,h.denominator,*(x.w.denominator for x in xs))
    w=[int(x.w*den) for x in xs];gain=[100*(unit[x.col]-1030000*1800*x.price)for x in xs]
    return xs,col,w,gain,high,den,int(l*den),int(h*den),tec

def optimize(inputs,rho,inc=0,budget=250,tec_zero=False):
    # All profits are integer multiples of 1/UNIT USD. rho is an integer percent.
    if not inputs:return inc,None,inc,0
    xs,col,w,gain,peak,den,L,H,tec=inputs
    if tec_zero:gain=[v-100*tec[c] for v,c in zip(gain,col)]
    best=inc;pick=None;used=0;pending=0
    def accept(s,v):
        nonlocal best,pick
        if v>best:best=v;pick=[xs[i]for i in s]
    def risk(cnt):
        return max((rho*peak[c]*m for c,m in cnt.items()),default=0)
    def node(pool,chosen,limit):
        r=10-len(chosen);s0=sum(w[i]for i in chosen)
        if s0>H or len(pool)<r:return
        p0=sum(gain[i] for i in chosen);cnt=Counter(col[i]for i in chosen);floor=risk(cnt)
        if r==1:
            for i in pool:
                if L<=s0+w[i]<=H:
                    v=p0+gain[i]-max(floor,rho*peak[col[i]]*(cnt[col[i]]+1))
                    if v>best:accept(chosen+(i,),v)
            return
        if s0+sum(nsmallest(r,(w[i] for i in pool)))>H or s0+sum(nlargest(r,(w[i]for i in pool)))<L:return
        groups=defaultdict(list)
        for i in pool:groups[col[i]].append(i)
        # As the cap on the largest contribution rises, a collection can supply
        # one additional item at each breakpoint. Track the best r permitted
        # adjusted rows. Ties may be opened in either order.
        steps=sorted((max(floor,rho*peak[c]*(cnt[c]+k)),c,k-1)for c,p in groups.items()for k in range(1,min(len(p),r)+1))
        def probe(lam):
            sc={i:gain[i]*den-lam*w[i]for i in pool}
            if rho:
                ranked={c:nlargest(r,p,key=sc.get) for c,p in groups.items()}
                pack=[];best_adj=None;tot=0
                for cap,c,j in steps:
                    i=ranked[c][j];key=sc[i]
                    if len(pack)==r and pack[0][0]>=key:continue
                    insort(pack,(key,i));tot+=key
                    if len(pack)>r:tot-=pack.pop(0)[0]
                    if len(pack)<r:continue
                    obj=tot-cap*den
                    if best_adj is None or obj>best_adj:
                        best_adj=obj;top=tuple(k for _,k in pack);fee=cap
            else:top=tuple(nlargest(r,pool,key=sc.get));fee=0
            val=p0+sum(gain[i]for i in top)-fee;sw=s0+sum(w[i]for i in top)
            if L<=sw<=H:accept(chosen+top,val)
            return val+lam*((H if lam>=0 else L)-sw)//den,sw,val,top,lam
        a=probe(0)
        if a[0]<=best or L<=a[1]<=H:return
        sign=1 if a[1]>H else -1;target=H if sign==1 else L
        tight=a
        for j in range(24):
            b=probe(sign*(2**j)*UNIT)
            if b[0]<tight[0]:tight=b
            if tight[0]<=best:return
            if sign*(b[1]-target)<=0:break
            a=b
        for j in range(26):
            if a[1]==b[1] or abs(b[4]-a[4])<=1:break
            lam=(a[2]-b[2])*den//(a[1]-b[1])
            if not min(a[4],b[4])<lam<max(a[4],b[4]):lam=(a[4]+b[4])//2
            u=probe(lam)
            if u[0]<tight[0]:tight=u
            if tight[0]<=best:return
            if u[1]==target:break
            if sign*(u[1]-target)>0:a=u
            else:b=u
        limit=min(limit,tight[0])
        if limit<=best:return
        # Forced-inclusion bound: ignore all other group limits and retain only
        # the unavoidable penalty of the mandatory items plus this candidate.
        lam=tight[4];sc={i:gain[i]*den-lam*w[i] for i in pool}
        other=sum(nlargest(r-1,sc.values()))
        threshold=(best+1-p0)*den-lam*((H if lam>=0 else L)-s0)-other
        pool=[i for i in pool if sc[i]-den*max(floor,rho*peak[col[i]]*(1+cnt[col[i]]))>=threshold]
        if len(pool)<r:return
        # Find a primal witness before branching, including one-swap repairs.
        for trial in [a,b,tight]:
            left=set(trial[3])
            if L<=trial[1]<=H:continue
            for i in trial[3]:
                l=L-trial[1]+w[i];h=H-trial[1]+w[i]
                rem=chosen+tuple(k for k in trial[3] if k!=i);cc=Counter(col[k]for k in rem)
                cost=risk(cc);value=sum(gain[k] for k in rem)
                for k in pool:
                    if k not in left and l<=w[k]<=h:
                        v=value+gain[k]-max(cost,rho*peak[col[k]]*(1+cc[col[k]]))
                        if v>best:accept(rem+(k,),v)
        if limit<=best:return
        diff=set(a[3])^set(b[3])
        pivot=max((i for i in pool if i in diff),key=lambda i:abs(r*w[i]-target+s0),default=pool[0])
        tail=[i for i in pool if i!=pivot]
        return limit,tail,pivot
    stack=[(10**36,list(range(len(xs))),())]
    while stack:
        bound,pool,chosen=stack.pop()
        if bound<=best:continue
        if used>=budget:
            pending=max([bound]+[z[0] for z in stack]);break
        used+=1
        z=node(pool,chosen,bound)
        if z:
            bound,tail,i=z
            stack.append((bound,tail,chosen));stack.append((bound,tail,chosen+(i,)))
    return best,pick,max(best,pending),used

def witness(t,q):
 a=evaluate(t,q);assert a and len(t)==len({x.asset for x in t})==10
 out=[(o['name'],o['p'],o['p']*o['ladder'][0][0]*R/1e9) for o in a['out']]
 out.sort(key=lambda z:-z[-1])
 ev=sum(v for n,p,v in out)-a['cost']
 return dict(ev=ev,ids=[x.asset for x in t],cols=label(t),cost=a['cost'],peak=out[0][2],name=out[0][0],tec=sum(v for n,p,v in out if isT(n)),win=sum(p for n,p,v in out if v>p*a['cost']),out=out)
def study(z,risks=(0,25,50,75,100),budget=150):
 r=material(z['d']);q=book(z['top'])
 regions=[compile_region(r,q,F(l),F(h),ids)for l,h,ub,ids in z['windows']]
 results={}
 for risk in risks:
    cutoff=0;w=None;ceiling=0;used=0
    for inp in regions:
        v,c,ub,n=optimize(inp,0 if risk=='T' else risk,cutoff,budget,risk=='T')
        used+=n
        if v>cutoff:cutoff=v;w=witness(c,q)
        ceiling=max(ceiling,ub)
    if w:assert abs(w['ev']-(w['tec'] if risk=='T' else w['peak']*risk/100)-cutoff/UNIT)<1e-8
    info=dict(value=cutoff/UNIT,upper=ceiling/UNIT,nodes=used,plan=w)
    results[str(risk)]=info
    print(z['k'],z['tag'],risk,*[round(v/UNIT*100,5)for v in [cutoff,ceiling]],used,flush=True)
 return results
def run(args):
    k,t,limit=args;f=folder/(k+t+'.gz');z=load(f)
    result=study(z,(100,75,50,25,0,'T'),limit)
    (ROOT/'results'/(k+t+'.json')).write_text(json.dumps(result,ensure_ascii=False),encoding='utf8')
