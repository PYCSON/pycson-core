"""Independent numerical check of third-order viability, conditional on
archived, unfiltered order prices. Uses SciPy HiGHS on reduced binary models."""
from stress312 import *
from scipy.optimize import milp,Bounds,LinearConstraint
import numpy as np
def verify(code):
    earlier=get('earlier312')['top'];now=get('pair312'+code)['top']
    top={n:min(v[2],now[n])for n,v in earlier.items()if len(v)>2 and n in now}
    book=public(top)
    names={c for (t,c),outs in O.items()if t=='Cla' and all(any(name(n,b)in top for b in BANDS)for n,l,h in outs)}
    rows=[x for x in src312(code,G)if I[unpack(x[1])[0]][1]in names]
    summary={}
    for mode in ('W0','M90','B90'):
        # B90 relaxes split purchases by using the lower item price, no fee
        # shortfall for small deposits. Both single-venue cases are separate.
        fixed=float(FIX)+(EXTRA_FIXED if mode=='B90' else 0)
        ceiling=get('depth312'+code)['3'][mode+'-all']['ub']-(EXTRA_FIXED if mode=='B90'else 0)
        if ceiling<=0:
            summary[mode]=dict(upper=ceiling,solves=0,witness=None);continue
        pool=defaultdict(list)
        for i,n,w,p,q,r in rows:
            y=offer(p,q,r,mode)
            if not y:continue
            v,m=y;x=item('manual',str(i),str(i),n,w,v)
            pool[x.col].append((x,m))
        peak=-1e9;cases=0;witness=None
        for lo,hi,rates in windows('Cla',False,book,names):
            opts=[];short=[]
            for k,(gain,floor)in rates.items():
                if floor*9506*98<12000*10000*100:continue
                line=[(float(gain/1800000*float(R)*.98-x.price/1000*float(A)),x,v)for x,v in pool[k]]
                opts.extend(line);short.extend(nlargest(6,[u for u,x,v in line]))
            if len(short)<10:continue
            # Dual bound for a mandatory item. Take the best capped 10
            # on each linearized objective. An item not picked displaces
            # at least the worst score, or the sixth of its capped group.
            by=defaultdict(list)
            for i,e in enumerate(opts):by[e[1].col].append(i)
            ix=[np.array(u)for u in by.values()]
            v=np.array([u for u,x,m in opts]);w=np.array([float(x.w)for u,x,m in opts])
            limit=np.full(len(v),np.inf);low=-2000;high=2000;ub=1e9
            for step in range(28):
                slope=(low+high)/2
                adjusted=v-w*slope
                shortlist=np.concatenate([j[np.argpartition(-adjusted[j],min(5,len(j)-1))[:6]]for j in ix])
                taken=shortlist[np.argsort(-adjusted[shortlist])[:10]]
                mult=max(slope*float(hi),slope*float(lo))
                value=adjusted[taken].sum()-fixed+mult
                ub=min(ub,value)
                if ub<-.05:break
                margin=np.full(len(v),adjusted[taken[-1]])
                for j in ix:
                    winners=np.intersect1d(taken,j,assume_unique=True)
                    if len(winners)==6:margin[j]=min(adjusted[winners])
                limit=np.minimum(limit,value+np.minimum(0,adjusted-margin))
                if w[taken].sum()>float(hi):low=slope
                elif w[taken].sum()<float(lo):high=slope
                else:break
            if ub<-.05:peak=max(peak,ub);continue
            a=[opts[j]for j in np.where(limit>=-.05001)[0]]
            if len(a)<10:peak=max(peak,-.05);continue
            cases+=1
            v=np.array([u for u,x,m in a]);w=[float(x.w)for u,x,m in a]
            mat=[np.ones(len(a)),w]+[[int(x.col==c)for u,x,m in a]for c in sorted(names)]
            z=milp(-v,integrality=1,bounds=Bounds(0,1),constraints=LinearConstraint(mat,[10,float(lo)-1e-8]+[0]*len(names),[10,float(hi)+1e-8]+[6]*len(names)),options=dict(mip_rel_gap=0,time_limit=12))
            if z.status==2:peak=max(peak,-.05);continue
            if z.status!=0:raise ValueError(str(z.message))
            peak=max(peak,-.05,-float(z.mip_dual_bound)-fixed)
            if z.fun+fixed<0:
                chosen=[(x,m)for (u,x,m),flag in zip(a,z.x)if flag>.5]
                exact=actual([x for x,m in chosen],[m for x,m in chosen],book,'all')
                if exact and (not witness or exact['cash']>witness):witness=exact['cash']
        summary[mode]=dict(upper=peak,solves=cases,witness=witness)
        print(code,mode,summary[mode],flush=True)
    dump('tight312'+code,summary)
if __name__=='__main__':
    for c in 'ABC':verify(c)
