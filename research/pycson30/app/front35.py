"""PYCSON 3.5. Enumerate all positive collection profiles within exact price/wear cells.
A branch budget converts missing solutions to an explicit unresolved count.
"""
from exposure import *
from itertools import combinations
from functools import lru_cache

def cheap(pool,req,w,p,lo,hi,limit,steps):
    """Cheapest selection in one cell and count vector, integer costs, bounded wear sum."""
    best=limit+1;ans=None;miss=False;vis=0
    todo=[(pool,req,(),lo,hi,0)]
    while todo:
        groups,m,t,L,H,spend=todo.pop()
        if steps[0]<=0:miss=True;break
        steps[0]-=1;vis+=1
        if spend>=best or H<0:continue
        if not m:
            if L<=0:best,ans=spend,t
            continue
        if spend+sum(p[i]for c,r in m.items() for i in groups[c][:r])>=best:continue
        if sum(min(w[i]for i in groups[c])*r for c,r in m.items())>H:continue
        if sum(max(w[i]for i in groups[c])*r for c,r in m.items())<L:continue
        if sum(m.values())==1:
            for i in groups[next(iter(m))]:
                if L<=w[i]<=H:
                    if spend+p[i]<best:best,ans=spend+p[i],t+(i,)
                    break
            continue
        def probe(num,den):
            nonlocal best,ans
            s=tuple(i for c,r in m.items() for i in (groups[c][:r] if num==0 else nsmallest(r,groups[c],key=lambda x:p[x]*den+num*w[x])))
            v=sum(w[i]for i in s);cost=spend+sum(p[i]for i in s)
            if L<=v<=H and cost<best:best,ans=cost,t+s
            # min adjusted - multiplier * target is a lower bound on integer cost.
            lb=cost+(num*(v-(H if num>=0 else L))+den-1)//den
            return lb,v,cost,s
        a=probe(0,1)
        if a[0]>=best:continue
        sign=1 if a[1]>H else -1;target=H if sign==1 else L
        b=probe(sign*(best+1),1)
        if b[0]>=best:continue
        if sign*(b[1]-target)>0:continue
        stop=False
        for j in range(32):
            if a[1]==b[1]:break
            k=b[2]-a[2];d=a[1]-b[1]
            if d<0:k,d=-k,-d
            u=probe(k,d)
            if u[0]>=best:stop=True;break
            if u[1]in(a[1],b[1]):break
            if sign*(u[1]-target)>0:a=u
            else:b=u
        if stop:continue
        diff=set(a[3])^set(b[3])
        if not diff:diff=set(a[3])
        i=max(diff,key=lambda x:abs(w[x]*sum(m.values())-target))
        c=next(c for c in m if i in groups[c]);tail=tuple(j for j in groups[c] if j!=i)
        if len(tail)>=m[c]:todo.append(({**groups,c:tail},m,t,L,H,spend))
        g=groups.copy();r=m.copy();r[c]-=1
        if not r[c]:del g[c],r[c]
        else:g[c]=tail
        todo.append((g,r,t+(i,),L-w[i],H-w[i],spend+p[i]))
    return ans,miss,vis

def surface(a,books,budget=140000,limit_time=None,stress=False,guard=500,ceiling=1.):
    # A fixed profile has identical proceeds anywhere within its cell.
    # Only the minimum attainable cost is needed per profile and cell.
    if len(a)<10:return [],dict(cells=0,profiles=0,short=0,nodes=0,unresolved=0,finished=True)
    q,regions=levels_for(a,books,guard);steps=[budget];solutions=[];count=short=undone=0;done=True
    for region in regions:
        if not region:continue
        xs,cols,w,_,_,den,L,H,_=region
        p=[x.price for x in xs]
        bins=defaultdict(list)
        for j,c in enumerate(cols):bins[c].append(j)
        bins={k:tuple(v)for k,v in bins.items()}
        keys=sorted(bins,key=lambda c:(len(bins[c]),c))
        N=len(keys);rate={};peak={};third={}
        for c in keys:
            out=list(outputs(xs[0].tier,c,xs[0].st,F(L,10*den)))
            rate[c]=sum(q.quote(n,v)*(180//len(out))*936341 for n,v in out)
            peak[c]=max(q.quote(n,v)*(180//len(out))*936341 for n,v in out)
            third[c]=sum((g[2]['price'] if len(g)>=3 else 0)*(180//len(out))*936341 for n,v in out for g in [q.fits(n,v)])
        scale=1800*1030000
        # Cheap necessary conditions at several wear shadow prices.
        lam=(0,1,4,10,20,40,80,160,320,640,1280,2560,5120,10000,-1,-4,-10,-20,-40,-80,-160,-320,-640,-1280,-2560,-5120,-10000)
        menu={}
        for c in keys:
            seg=[[0]+list(accumulate(nsmallest(10,(p[i]*den+b*w[i] for i in bins[c]))))for b in lam]
            menu[c]=[[r*rate[c]*den-scale*row[r]for row in seg]for r in range(len(seg[0]))]
        suffix=[None]*(N+1);suffix[N]=[[0]*len(lam)]+[[]for _ in range(10)]
        for j in reversed(range(N)):
            o=menu[keys[j]];parent=suffix[j+1];dp=[]
            for k in range(11):
                options=[[x+y for x,y in zip(o[r],parent[k-r])]for r in range(min(k+1,len(o))) if parent[k-r]]
                dp.append([max(xs)for xs in zip(*options)])
            suffix[j]=dp
        stack=[(0,10,{},[b*(H if b>0 else L)*scale for b in lam])]
        while stack:
            if steps[0]<=0 or (limit_time and time.monotonic()>limit_time):done=False;break
            j,k,m,adj=stack.pop()
            if k:
                c=keys[j];options=menu[c]
                for r in range(min(k+1,len(options))):
                    relax=suffix[j+1][k-r]
                    if not relax:continue
                    count+=1
                    term=options[r]
                    if any(x+y+z<=0 for x,y,z in zip(adj,term,relax)):continue
                    stack.append((j+1,k-r,{**m,c:r} if r else m,[x+y for x,y in zip(adj,term)]))
                continue
            short+=1
            if short>3500:done=False;break
            pot=sum(rate[c]*r for c,r in m.items())
            big=max(peak[c]*r for c,r in m.items())
            if big>ceiling*pot+1e-4:continue
            cap=(pot-1)//scale
            if stress:
                # Joint shock and third order dominate single stresses.
                cap=min(((4*pot-big)*94-1)//(4*98*scale),(sum(third[c]*r for c,r in m.items())-1)//scale)
                if any(v <= (pot-scale*(cap+1))*den for v in adj):continue
            idx,miss,vis=cheap({c:bins[c]for c in m},m,w,p,L,H,cap,steps)
            undone+=int(miss)
            if idx is not None:
                plan=liquidity([xs[i]for i in idx],q,guard)
                require(plan['missing']==0 and plan['ev']>0,'inconsistent frontier')
                plan['top2']=sum(nlargest(2,(o['q'][1]*o['p']*.001*NET for o in plan['out'])))/(plan['ev']+plan['cost'])
                plan['safe']=min(plan['combined'],plan['r3'],plan['any1'])
                plan['noTec']=not any(isT(o['n'])for o in plan['out'])
                plan['cell']=[L/den,H/den]
                solutions.append(plan)
        if not done:break
    return solutions,dict(cells=len(regions),profiles=count,short=short,nodes=budget-steps[0],unresolved=undone,finished=done and not undone)
def best(ps,metric='ev',cap=1,ban=False):
    return max((x for x in ps if x['peak_fraction']<=cap+1e-12 and (not ban or x['noTec'])),key=lambda x:(x[metric],x['ev'],-x['peak_fraction']),default=None)
def selected(ps):
    return dict(base=best(ps),half=best(ps,cap=.5),third=best(ps,cap=.35),naked=best(ps,ban=True),safe=best(ps,'safe'),balanced=best(ps,'safe',.50),least=min(ps,key=lambda x:(x['peak_fraction'],-x['ev']),default=None),fail=best(ps,'zero1'))
