"""Third-order audit of eligible archival observations. No network or identifier export."""
from collections import Counter, defaultdict
from itertools import product
from dataclasses import dataclass
from pathlib import Path
import json,struct,zipfile,argparse
import numpy as np
from scipy.sparse import coo_matrix
from scipy.optimize import Bounds, LinearConstraint, milp
import rolling314 as ro

c=ro.c
TYPES={'PYCSON31':('Con',''),'PYCSON32':('Mil',''),'PYCSON37':('Cla',''),
       'PYCSON39':('Cla','StatTrak™ ')}
SCOPE={'PYCSON31':'consumer','PYCSON32':'mil','PYCSON37':'normal','PYCSON39':'st'}


def unpack(sample,schema):
    tier,prefix=TYPES[sample['format']]
    ins={}
    exits={}
    for t,g,inputs,outputs in schema:
        if t!=tier or g=='The Arabesque Collection':
            continue
        g=g.removeprefix('The ').removesuffix(' Collection')
        for name,a,b in inputs:
            c.check(prefix+name not in ins)
            ins[prefix+name]=(g,a/100,b/100)
        exits[g]=[(prefix+name,a/100,b/100) for name,a,b in outputs]
    items={}
    for price,title,raw,*_ in sample['frame']['d'].values():
        name,grade=title.rsplit(' (',1)
        if name not in ins:
            continue
        g,a,b=ins[name]
        w=float(raw)
        k=ro.GRADES.index(grade[:-1])
        c.check(a-1.e-7<=w<=b+1.e-7 and ro.EDGES[k]<=w<=ro.EDGES[k+1]
                and type(price) is int and 0<price<=1e9)
        key=(name,struct.pack('>f',w))
        if key not in items or items[key].price>price/1000:
            items[key]=ro.Row(g,key,price/1000,max(0.,min(1.,(w-a)/(b-a))))
    bids={}
    seen=set()
    known={}
    for name,b in sample['books'].items():
        orders,verified=[],{}
        for x in b['orders']+b['unknown_quotes']:
            if x['filters'] is not None or x['remaining']<=0:
                continue
            c.check(x['tag'] not in seen and type(x['price']) is int and x['price']>0)
            seen.add(x['tag'])
            orders.append(x['price']/1000)
            if 'buyer' in x:
                u=x['buyer']
                verified[u]=max(verified.get(u,0.),x['price']/1000)
        bids[name]=sorted(orders,reverse=True)
        known[name]=sorted(verified.values(),reverse=True)
    groups={r.group for r in items.values()}
    return list(items.values()),{g:x for g,x in exits.items() if g in groups},bids,known


def windows(exits,bids,k,strict,*,allow_single=False):
    """Partition the normalized wear axis using all outputs with sufficient depth."""
    by=defaultdict(list)
    cuts={0.,1.}
    for g,skins in exits.items():
        choices=[]
        for skin,a,b in skins:
            possible=[]
            for j,grade in enumerate(ro.GRADES):
                title=skin+' ('+grade+')'
                q=bids.get(title,[])
                if len(q)<k or (strict and q[2]*.9506*.98<12):
                    continue
                lo=max(0.,(ro.EDGES[j]+(ro.GUARD if j else 0.)-a)/(b-a))
                hi=min(1.,(ro.EDGES[j+1]-(ro.GUARD if j<4 else 0.)-a)/(b-a))
                if hi>lo:
                    possible.append((title,lo,hi))
            choices.append(possible)
        for z in product(*choices):
            lo=max(t[1] for t in z)
            hi=min(t[2] for t in z)
            if lo<hi:
                cuts.update((lo,hi))
                by[g].append((lo,hi,tuple(t[0] for t in z)))
    seen=set()
    cuts=sorted(cuts)
    for a,b in zip(cuts,cuts[1:]):
        mid=(a+b)/2
        active={g:(lo,hi,names) for g,regions in by.items() for lo,hi,names in regions if lo<=mid<hi}
        ident=tuple(sorted(active.items()))
        if len(active)<(1 if allow_single else 2) or ident in seen:
            continue
        seen.add(ident)
        yield max(t[0] for t in active.values()),min(t[1] for t in active.values()),{g:t[2] for g,t in active.items()}


@dataclass(frozen=True)
class CostBasis:
    """One fixed withdrawal, one funding fee per site. Identical rates across
    venues are an explicit scenario. Gross and wallet benchmarks set charges
    to zero. The legacy safety floor, when requested, is a separate screen.
    """
    buy: float=c.BUY
    sell: float=c.SELL
    fixed: float=.99
    site: float=c.SITE
    residual: float=c.RESIDUAL
    spend: float=1.03
    min_in: float=5.

    def __post_init__(self):
        c.check(all(np.isfinite(x) and x>=0. for x in vars(self).values())
                and self.sell>0 and self.spend>0 and self.buy>self.residual*self.spend)

    def cost(self,amounts):
        return self.fixed+sum(self.site+self.buy*a+
                              self.residual*max(0.,self.min_in-self.spend*a) for a in amounts)


LEGACY=CostBasis()


def rank_windows(items,exits,bids,k,strict,coupons,fraction,*,basis=LEGACY,max_per=6):
    """Admissible net ceilings. The lists may overlap only in this relaxation."""
    c.check(type(max_per) is int and 1<=max_per<=10)
    slopes=np.r_[-np.geomspace(.02,10000,44),0.,np.geomspace(.02,10000,44)]
    by=defaultdict(list)
    for r in items:
        by[r.group].append(r)
    curves={}
    for g,group in by.items():
        wear=np.array([x.wear for x in group])
        price=np.array([x.price for x in group])*basis.buy
        for scale in {1.,1-fraction}:
            z=slopes[:,None]*wear+scale*price
            m=min(len(group),max_per)
            curves[g,scale]=np.partition(z,m-1,axis=1)[:,:m]
    caps=[]
    for lo,hi,active in windows(exits,bids,k,strict,allow_single=max_per==10):
        # Looking up an absent series must not create a phantom price curve.
        if sum(min(max_per,len(by.get(g,()))) for g in active)<10:
            continue
        limits=[]
        for rank in ([3,2] if strict else [k]):
            credit={g:sum(bids[o][rank-1] for o in names)*basis.sell/(10*len(names))
                    for g,names in active.items()}
            cap=10*slopes*np.where(slopes>=0,hi,lo)-basis.fixed-basis.site-int(strict and rank==2)
            for count,scale in ((10-coupons,1.),(coupons,1-fraction)):
                if not count:
                    continue
                ar=np.concatenate([credit[g]-curves[g,scale] for g in active if g in by],axis=1)
                cap+=np.partition(ar,-count,axis=1)[:,-count:].sum(axis=1)
            limits.append(float(np.min(cap)))
        caps.append((min(limits)+1.e-6,lo,hi,active))
    return sorted(caps,key=lambda v:-v[0])


def solve(items,exits,bids,k=3,strict=False,coupons=0,fraction=0.,without=(),*,mixed=False,allocation=None,detail=False,basis=LEGACY,max_per=6):
    """Exact per-band integer selection, default 6/series. Optional coupons on real wears.
    For fixed binary picks the optimal continuous rebates fill the priciest picks first.
    """
    c.check(k>=1 and (not strict or k==3) and 0<=coupons<=10 and 0<=fraction<=1)
    # A mixed-only solve activates both sites. Last key element denotes the
    # site. Two quotes with the same preceding identity share one slot.
    # Rebates would be nonlinear across separate site thresholds.
    if mixed:
        c.check(not coupons and all(x.key[-1] in ('W','Market') for x in items))
    def identity(x):
        return x.key[:-1] if mixed else x.key
    if allocation is not None:
        c.check(sum(allocation.values())==10 and all(type(x) is int and 1<=x<=max_per for x in allocation.values()))
        exits={g:o for g,o in exits.items() if g in allocation}
    winner=None
    eligible={g:v for g,v in exits.items() if g not in without}
    for cap,lo,hi,active in rank_windows(items,eligible,bids,k,strict,coupons,fraction,basis=basis,max_per=max_per):
        if winner and cap<winner['score']:
            break
        if allocation is not None and set(active)!=set(allocation):
            continue
        pool=[x for x in items if x.group in active]
        counts=Counter(x.group for x in pool)
        if sum(min(max_per,n) for n in counts.values())<10:
            continue
        n=len(pool)
        rebates=n if coupons else 0
        dim=n+rebates+2+int(mixed)
        p=np.array([x.price for x in pool])
        groups={g:[i for i,x in enumerate(pool) if x.group==g] for g in active}
        credit=lambda g,j:sum(bids[t][j-1] for t in active[g])*basis.sell/(10*len(active[g]))
        entries=[]
        low=[]
        high=[]
        def add(vals,a=-np.inf,b=np.inf):
            entries.extend((len(low),i,v) for i,v in vals if v)
            low.append(a)
            high.append(b)
        add([(i,1) for i in range(n)],10,10)
        for g,ids in groups.items():
            if allocation is None:
                add([(i,1) for i in ids],b=max_per)
            else:
                add([(i,1) for i in ids],allocation[g],allocation[g])
        add([(i,10000*x.wear) for i,x in enumerate(pool)],lo*100000,hi*100000-(.00001 if hi<1 else 0))
        cash=[(i,credit(x.group,k)) for i,x in enumerate(pool)]
        add(cash+[(dim-1,-1)],a=0.)
        if strict:
            add([(i,credit(x.group,2)) for i,x in enumerate(pool)]+[(dim-1,-1)],a=1.)
            for g,outs in active.items():
                max_contribution=max(bids[t][2] for t in outs)*basis.sell/(10*len(outs))
                add([(i,.45*v) for i,v in cash]+[(i,-max_contribution) for i in groups[g]],a=0.)
        price=[(i,z) for i,z in enumerate(p)]
        if coupons:
            add([(n+i,1) for i in range(n)],b=coupons)
            for i,z in enumerate(p):
                add([(i,1),(i+n,-1)],a=0.)
                price.append((i+n,-fraction*z))
        if mixed:
            same=defaultdict(list)
            for i,x in enumerate(pool):
                same[identity(x)].append((i,1))
            for ids in same.values():
                if len(ids)>1:
                    add(ids,b=1)
            for j,site in enumerate(('W','Market')):
                ids=[i for i,x in enumerate(pool) if x.key[-1]==site]
                add([(i,1) for i in ids],a=1)
                add([(i,basis.spend*p[i]) for i in ids]+[(dim-2-j,1)],a=basis.min_in)
        else:
            add([(i,basis.spend*v) for i,v in price]+[(dim-2,1)],a=basis.min_in)
        target=np.zeros(dim)
        for i,v in price:
            target[i]=basis.buy*v
        target[-2-int(mixed):-1]=basis.residual
        target[-1]=-1.
        aa,bb,vv=zip(*entries)
        mat=coo_matrix((vv,(aa,bb)),shape=(len(low),dim)).tocsc()
        res=milp(target,integrality=[1]*n+[0]*(dim-n),bounds=Bounds([0.]*(dim-1)+[-np.inf],
            [1.]*(n+rebates)+[basis.min_in]*(1+int(mixed))+[np.inf]),constraints=LinearConstraint(mat,low,high),
            options={'time_limit':24.,'mip_rel_gap':0.})
        if res.status==2:
            continue
        if res.status!=0 or abs(res.fun-res.mip_dual_bound)>1.e-5:
            raise ArithmeticError('uncertified optimization')
        chosen=sorted((r for r,x in zip(pool,res.x) if x>.5),key=lambda r:-r.price)
        mix=Counter(x.group for x in chosen)
        mean=sum(x.wear for x in chosen)/10
        c.check(len(chosen)==len({identity(x) for x in chosen})==10 and max(mix.values())<=max_per and
                lo-1.e-10<=mean and (mean<hi or mean==hi==1.))
        ask=sum(x.price for x in chosen)
        eligible=sum(x.price for x in chosen[:coupons])
        cost=basis.cost([ask-fraction*eligible])
        if mixed:
            paid=Counter()
            for x in chosen:
                paid[x.key[-1]]+=x.price
            c.check(len(paid)==2)
            cost=basis.cost(paid.values())
        outcomes=[(name,mix[g]/(10*len(active[g]))) for g in mix for name in active[g]]
        c.check(abs(sum(prob for name,prob in outcomes)-1.)<1.e-8)
        nets=[sum(bids[name][i]*prob*basis.sell for name,prob in outcomes)-cost if
              all(len(bids[name])>i for name,prob in outcomes) else None for i in range(max(k,5))]
        score=min(nets[2],nets[1]-1) if strict else nets[k-1]
        c.check(abs(score+res.fun+basis.fixed+basis.site*(1+int(mixed)))<2e-5)
        c.check(score<=cap+1e-6)
        if winner is not None and winner['score']>=score-1e-8:
            continue
        peak=max(bids[t][k-1]*prob*basis.sell for t,prob in outcomes)/(nets[k-1]+cost)
        floor=min(bids[t][k-1]*.9506*.98 for t,prob in outcomes)
        if strict:
            c.check(peak<=.4500001 and floor>=12.)
        winner=dict(score=score,mix=dict(mix),mean=mean,net=nets,cost=cost,ask=ask,eligible=eligible,
                    peak=peak,floor=floor,grades=dict(Counter(t.rsplit(' (',1)[1][:-1] for t,q in outcomes)),
                    inputs=dict(Counter(r.key[0] for r in chosen)),depth={t:[q,bids[t][:5]] for t,q in outcomes})
        if mixed:
            winner['paid']=dict(paid)
        if detail:
            winner['discounted']=[(x.key[0],x.price) for x in chosen[:coupons]]
            winner['interval']=[lo,hi]
            if allocation is not None:
                c.check(dict(mix)==allocation)
    return winner


def measure(sample,schema,detail):
    rows,exits,bids,known=unpack(sample,schema)
    actual=solve(rows,exits,bids)
    top=solve(rows,exits,bids,1)
    strict=solve(rows,exits,bids,3,True)
    result=dict(materials=len(rows),series=list(sorted(exits)),names=len(bids),
                depth_counts=[sum(len(q)>=j for q in bids.values()) for j in range(1,6)],
                known3=sum(len(q)>=3 for q in known.values()),base=actual,top=top,gate=strict)
    if strict and detail:
        for tag,n,f in [('two_free',2,1.),('three_half',3,.5),('two_half',2,.5)]:
            result[tag]=solve(rows,exits,bids,3,True,n,f)
        result['deep']=solve(rows,exits,bids,5)
        if 'Prisma 2' in exits:
            result['independent']=solve(rows,exits,bids,3,True,without=('Prisma 2',))
            result['independent_free']=solve(rows,exits,bids,3,True,2,1.,('Prisma 2',))
    return result


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('schema',type=Path)
    ap.add_argument('out',type=Path)
    ap.add_argument('reports',type=Path,nargs='+')
    ap.add_argument('--detail',action='store_true')
    args=ap.parse_args()
    with zipfile.ZipFile(args.schema) as z:
        schema=json.loads(z.read('PYCSON_313_replay/app/schema.json'))
    answer={}
    for path in args.reports:
        raw=json.loads(path.read_text(encoding='utf-8-sig'))
        samples=raw.get('samples') or [raw['sample']]
        for sample in samples:
            key=SCOPE[sample['format']]
            value=measure(sample,schema,args.detail)
            answer.setdefault(key,[]).append(value)
            print(key,value['materials'],value['depth_counts'],*[round(value[t]['score'],4) if value.get(t)
                else None for t in ('base','top','gate','two_free','three_half','independent_free')],flush=True)
            args.out.write_text(json.dumps(answer,indent=2,allow_nan=False)+'\n',encoding='utf8')
