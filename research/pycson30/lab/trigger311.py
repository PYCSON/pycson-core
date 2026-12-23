"""Physical wear feasibility, exact integer screen and checked witnesses.
Scenarios change costs only. Public bids are frozen at their paired proxy."""
from rent311 import *
from scipy.optimize import milp,Bounds,LinearConstraint
import numpy as np
def sieved(s,g,cap,bps,changed_only=False,target=0):
    threshold=math.floor(((0 if bps<0 else FIX)+target)*10**9)
    with prepare311(s,g).open()as f:
        t=subprocess.check_output([str(WORK/'sieve311'),str(index311(g)),str(cap),str(bps),str(int(changed_only)),str(threshold)],stdin=f,text=True)
    cells=[];needed=set()
    for line in t.splitlines():
        j,l,h,u,*v=map(int,line.split());a=dict(zip(v[::2],v[1::2]))
        cells.append((j,l,h,u,a));needed.update(a)
    return threshold,cells,needed
def refine(a,l,h,w,cols,cap,cut):
    # Repeat the forced-member necessary condition after removing any
    # physically impossible price spike. Every comparison uses integers.
    for _ in range(12):
        a=trim(a,l,h,w)
        if not a:return {}
        def limits(m):
            scores={i:v*D-w[i]*m for i,v in a.items()}
            count=Counter();worst={};take=[];num=0
            for i in sorted(scores,key=scores.get,reverse=True):
                c=cols[i]
                if count[c]>=(cap if c==CORE else 6):continue
                take.append(i);count[c]+=1;worst[c]=scores[i]
                if len(take)==10:break
            if len(take)<10:return None
            return sum(scores[i]for i in take)+m*(h if m>0 else l),scores,worst,scores[take[-1]],count,sum(w[i]for i in take)
        lo,hi=-10**14,10**14;keep=set(a)
        for step in range(38):
            m=(lo+hi)//2;r=limits(m)
            if not r:return {}
            ub,z,floor,weak,count,wear=r
            if ub<=cut*D:return {}
            keep={i for i in keep if ub+z[i]-(floor[cols[i]] if count[cols[i]]==(cap if cols[i]==CORE else 6) else weak)>cut*D}
            if len(keep)<10:return {}
            if wear>h:lo=m+1
            elif wear<l:hi=m-1
            else:break
        if len(keep)==len(a):break
        a={i:a[i]for i in a if i in keep}
    return a
def witness(a,l,h,w,cols,cap,cut):
    ids=list(a);n=len(ids);A0=[np.ones(n),[w[i]/D for i in ids]]
    lo=[10,l/D-1e-10];hi=[10,h/D+1e-10]
    for c in sorted({cols[i]for i in ids}):
        A0.append([int(cols[i]==c)for i in ids]);lo.append(0);hi.append(cap if c==CORE else 6)
    v=np.array([a[i]/1e9 for i in ids])
    r=milp(-v,integrality=np.ones(n),bounds=Bounds(0,1),constraints=LinearConstraint(np.array(A0),lo,hi),options={'time_limit':2,'mip_rel_gap':1e-7})
    if r.x is not None:
        take=[i for i,b in zip(ids,r.x)if b>.5]
        if len(take)==10 and sum(a[i]for i in take)>cut:return take
def scenario(s,g,cap,bps,changed_only=False,target=0):
    cut,cells,needed=sieved(s,g,cap,bps,changed_only,target)
    out=dict(cells=len(cells),before=len(needed),left=0,flag='no',top=None)
    if not needed:return out
    data={int(i):x for i,x in obtain(s,g,set(map(str,needed))).items()}
    w={i:int(x.w*D)for i,x in data.items()};cols={i:x.col for i,x in data.items()}
    q=public(get(s)['top']);d=changed(s,g)
    for j,l,h,u,old in sorted(cells,key=lambda b:-b[3]):
        if out['top'] and u/1e9-(0 if bps<0 else float(FIX))<=out['top']['line']:continue
        a=refine(old,l,h,w,cols,cap,cut)
        if not a:continue
        out['left']+=1
        if not out['top']:out['flag']='open'
        ids=witness(a,l,h,w,cols,cap,cut)
        if not ids:continue
        p=price311([data[i]for i in ids],q,('low'if bps<0 else 'std')+str(cap))
        if not p:continue
        basis=sum(data[i].price for i in ids if not changed_only or i in d)/1000
        ask=p['ask']-basis*max(0,bps)/10000
        net=p['ev']if bps==-1 else val(p['gross'],ask,200)
        if net<=target:continue
        assert abs(net+(0 if bps<0 else float(FIX))-sum(a[i]for i in ids)/1e9)<1e-7
        if out['top']and net<=out['top']['line']:continue
        p.update(line=net,basis=basis,discount=bps,changed=len(set(ids)&d))
        out.update(flag='yes',top=p)
    return out
def experiment(s):
    z={}
    for g in GROUPS:
        a=get('route311_'+s+'_'+g);b=z[g]={}
        for n in range(7):
            k='low'+str(n);v=a[k]
            if v['ub']<=0:continue
            if v.get('ev',0)>0:
                b[k]=dict(flag='yes',top=dict(v,line=v['ev']));continue
            b[k]=scenario(s,g,n,-1)
        if a['d1000']['ub']>0:
            for disc in (800,900,1000):
                b['d'+str(disc)]=scenario(s,g,0,disc)
        if s in MAP:
            for disc in (1000,2000):b['change'+str(disc)]=scenario(s,g,0,disc,True)
        if b:print(s,g,' '.join(k+':'+str(round(r['top']['line'],4)if r['top']else r['flag']) for k,r in b.items()),flush=True)
    dump('refine311_'+s,z)
if __name__=='__main__':
    for s in sys.argv[1:]:experiment(s)
