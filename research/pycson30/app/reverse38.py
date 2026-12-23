"""Open last slot. Search candidate 9-input baskets by price and wear,
then compute exact conservative mills for the selected baskets."""
from econ38 import *
from bisect import bisect_left,bisect_right,insort
from functools import lru_cache
from itertools import chain
def windows(t,st,q,active):
    br={F(0),F(10)};groups=[];eps=F(1,10000);edge=F(1,20)
    for (tier,c),outs in O.items():
        if t!=tier or c not in active:continue
        if not all(any(len(q.get(name((PFX if st else '')+n,b),()))>q.rank for b in BANDS)for n,l,h in outs):continue
        groups.append(c)
        for n,l,h in outs:
            for cut in CUT:
                for x in (cut-edge,cut+edge):br.add(10*(x-l)/(h-l))
            for b in BANDS:
                for a in q.get(name((PFX if st else '')+n,b),()):
                    if f:=a['filters']:
                        for x in [100*F(str(f.get('float_min',0)))+eps,100*F(str(f.get('float_max',1)))-eps]:br.add(10*(x-l)/(h-l))
    br=sorted(x for x in br if 0<=x<=10)
    for l,h in zip(br,br[1:]):
        table={}
        for c in groups:
            out=list(outputs(t,c,st,(l+h)/20))
            if any(abs(v-u)<=edge for _,v in out for u in CUT):continue
            bids=[q.quote(n,v)for n,v in out]
            if None in bids:continue
            # Revenue per input, in 1/1,800,000 USD.
            table[c]=(sum(bids)*(180//len(out)),min(bids))
        if table:yield l,h,table

def threshold(g,spend,shock=200,target=1000):
    # g is in ticks of 1/1,800,000 USD. Spend, target, answer are mills.
    # If total purchased is under $5 deposited, credit unspent balance only at exit.
    remaining=R*(10000-shock)/10000*F(g,1800)-1000*FIX-target
    total=math.floor(remaining/A)
    if total*103<500000:
        gap=CARRY*F(1039,1000)-F(985,1000)*FX
        total=math.floor((remaining-gap*5000)/(A-F(103,100)*gap))
    return total-spend
class Range:
    """Cheapest distinct listing strictly inside a normalized wear band."""
    def __init__(self,xs):
        seq=sorted(xs,key=lambda x:(x.w,x.price,x.asset))
        self.xs=seq;self.w=[x.w for x in seq]
        self.N=n=len(seq);tree=self.tree=[None]*n+[(x.price,i)for i,x in enumerate(seq)]
        for i in reversed(range(1,n)):tree[i]=min(tree[2*i],tree[2*i+1])
    def minimum(self,l,h):
        l+=self.N;h+=self.N;y=(1<<62,-1)
        while l<h:
            if l&1:y=min(y,self.tree[l]);l+=1
            if h&1:h-=1;y=min(y,self.tree[h])
            l//=2;h//=2
        return y
    def query(self,l,h,reserved):
        def rec(left,right):
            p,i=self.minimum(left,right)
            if i<0 or self.xs[i].asset not in reserved:return p,i
            return min(rec(left,i),rec(i+1,right))
        p,i=rec(bisect_right(self.w,l),bisect_left(self.w,h))
        return self.xs[i] if i>=0 else None

def frontier(xs):
    # For the supporting-line heuristic, only retain candidates that can
    # enter their collection's nine cheapest adjusted prices at some slope.
    out=[];a=[];b=[]
    for x in sorted(xs,key=lambda x:(x.price,x.asset)):
        keep=False
        for line,w in ((a,x.w),(b,-x.w)):
            if len(line)<9 or w<line[-1]:
                insort(line,w);del line[9:];keep=True
        if keep:out.append(x)
    return out
def bases(groups,l,h,tbl,discount):
    P=[(c,x)for c in tbl for x in groups[c]]
    if len(P)<9:return
    xs=[x for c,x in P];u=[float(x.w)for x in xs]
    v=[tbl[c][0]*discount-x.price for c,x in P]
    def probe(m):
        z=nlargest(9,range(len(u)),key=lambda i:v[i]-m*u[i])
        return z,sum(v[i]for i in z),sum(u[i]for i in z)
    low=float(l)-1;high=float(h)
    b=probe(0)
    if low<b[2]<high:
        yield [xs[i]for i in b[0]];return
    sign=1 if b[2]>=high else -1
    dest=high if sign>0 else low
    end=probe(sign*10**12)
    if sign*(end[2]-dest)>=0:return
    best=b
    for j in range(21):
        if best[2]==end[2]:break
        t=probe((best[1]-end[1])/(best[2]-end[2]))
        if t[2]in (best[2],end[2]):break
        if sign*(t[2]-dest)>=0:best=t
        else:end=t
    # An exchange changes total normalized wear by at most one.
    bag=set(best[0]);goal=set(end[0]);score=best[1]
    for i,j in zip(sorted(bag-goal,key=lambda j:v[j]),sorted(goal-bag,key=lambda j:-v[j])):
        bag.remove(i);bag.add(j)
        if low<sum(u[k]for k in bag)<high:
            yield [xs[k]for k in sorted(bag)];break
    if low<end[2]<high:yield [xs[i] for i in end[0]]
def scan(a,q,starts=(),shock=200,target=1000,limit=180):
    if len(a)<9:return [],dict(cells=0,prices=0,with_market=0)
    first=next(iter(a.values())); t,st=first.tier,first.st
    xs=defaultdict(list)
    for x in a.values():
        assert (x.tier,x.st)==(t,st)
        xs[x.col].append(x)
    lookup={c:Range(v)for c,v in xs.items()}
    fronts={c:frontier(v)for c,v in xs.items()}
    discount=float(R*(10000-shock)/10000/A/1800)
    forced={tuple(sorted(set(p)-{i}))for p in starts for i in p if set(p)<=a.keys() and len(p)==10}
    force=[([a[i] for i in ids],sum(a[i].w for i in ids)) for ids in sorted(forced)]
    menu={};stats=Counter(cells=0,prices=0,with_market=0)
    for l,h,tbl in windows(t,st,q,xs):
        stats['cells']+=1;seen=set()
        gen=bases(fronts,l,h,tbl,discount)
        for nine in chain(gen,(b for b,w in force if l-1<w<h and all(x.col in tbl for x in b))):
            ids=tuple(sorted(x.asset for x in nine))
            if ids in seen:continue
            seen.add(ids)
            w=sum(x.w for x in nine);lo=l-w;hi=h-w
            if hi<=0 or lo>=1:continue
            cost=sum(x.price for x in nine);g=sum(tbl[x.col][0]for x in nine);mn=min(tbl[x.col][1]for x in nine)
            for c,(score,floor) in tbl.items():
                gross=g+score
                if gross*discount-cost<0:continue
                cap=threshold(gross,cost,shock,target)
                if cap<=0:continue
                stats['prices']+=1
                u=lookup[c].query(lo,hi,ids)
                if u is not None:stats['with_market']+=1
                z=dict(c=c,ids=list(ids),lo=str(max(F(0),lo)),hi=str(min(F(1),hi)),cap=cap,base=threshold(gross,cost,0,0),
                    slot=u.asset if u else None,price=u.price if u else None,locked=cost,raw=gross/1800000,
                    exit_ok=min(mn,floor)*.98*.97*(1-shock/10000)>=12000)
                key=(c,ids,z['lo'],z['hi'])
                menu[key]=z
    vals=sorted(menu.values(),key=lambda z:(z['price']is None,(z['price']or 10**9)/z['cap'],-z['cap']))
    stats['unique']=len(vals)
    if not limit:return vals,dict(stats)
    diverse={};rest=[]
    for z in vals:
        if z['c'] not in diverse:diverse[z['c']]=z
        else:rest.append(z)
    return (list(diverse.values())+rest)[:limit],dict(stats)

def paired_rows(menu,a,limit=None):
    """Open an additional slot without changing the eight remaining inputs.
    Keep collective normalized wear inside the original stable quote window."""
    pairs={};seen=set()
    for r in menu:
        if not r.get('slot'):continue
        for i in sorted(r['ids'],key=lambda x:-a[x].price):
            mate=a[i];left=tuple(j for j in r['ids']if j!=i)
            groups=tuple(sorted([mate.col,r['c']]))
            low=F(r['lo'])+mate.w;high=F(r['hi'])+mate.w
            if (left,groups) in seen:continue
            seen.add((left,groups))
            cap=r['cap']+mate.price
            y=dict(ids=left,groups=groups,lo=str(low),hi=str(high),cap=cap,paid=r['price']+mate.price,base=r['base']+mate.price,
                   trigger=(r['slot'],i),ok=r['exit_ok'])
            pairs[left,groups]=y
    seq=sorted(pairs.values(),key=lambda z:(not z['ok'],z['paid']/z['cap']))
    return seq[:limit]

def pair_hits(rows,changed):
    """Find co-moves only. Both slots must be fresh or cheaper; never use the same asset twice."""
    by=defaultdict(list)
    for x in changed:by[x.col].append(x)
    trees={c:Range(t) for c,t in by.items()}
    cheap={c:min(t.price for t in v)for c,v in by.items()}
    count=0
    for r in rows:
        c,d=r['groups']
        if c not in by or d not in by or cheap[c]+cheap[d]>r['cap']:continue
        if len(by[c])>len(by[d]):c,d=d,c
        ids=set(r['ids']);l,h=F(r['lo']),F(r['hi'])
        for x in by[c]:
            if x.asset in ids or x.price+cheap[d]>r['cap']:continue
            y=trees[d].query(l-x.w,h-x.w,ids|{x.asset})
            if y and x.price+y.price<=r['cap']:
                yield r,x,y

def shortlist(menu,k=3,depth=12):
    """Limit reuse within the watch list; never a claim of independent positions."""
    pool=sorted((r for r in menu if r['slot'] and r['exit_ok']),key=lambda r:r['price']/r['cap'])
    out=[];counts=Counter()
    for z in pool:
        if any(counts[x]>=k for x in z['ids']):continue
        out.append(z);counts.update(z['ids'])
        if len(out)>=depth:break
    return out
