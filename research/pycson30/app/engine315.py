"""PYCSON 3.15. Local inverse price and wear matching. No network dependencies."""
from bisect import bisect_left
from collections import Counter
from dataclasses import dataclass
from itertools import product
import math
import struct
import target314 as target

CARRY=1+.05*14/365
BUY=1.039*CARRY
SITE=.35*CARRY
SELL=.98*.985*.99
UNIT=1<<96
EPS=1e-7
ST='StatTrak™ '
# Per group: output wear class (0..4) is fixed, input counts may change.
SPECS={
 'spy':[
 ('Spy Tech',2,'M4A1-S | Fatal Glitch',3,(0,1),[('AK-47 | AUTOEXEC',0,1,2),('Glock-18 | Ghost Protocol',0,.9,2)]),
 ('Revolution',4,'UMP-45 | Wild Child',2,(0,1),[('AK-47 | Head Shot',0,1,2),('M4A4 | Temukau',0,.8,2)]),
 ('Snakebite',3,'MP9 | Food Chain',3,(0,1),[('M4A4 | In Living Color',0,.79,2),('USP-S | The Traitor',0,1,2)]),
 ('Recoil',1,'Sawed-Off | Kiss♥Love',4,(0,1),[('AWP | Chromatic Aberration',0,.7,2),('USP-S | Printstream',0,.85,2)])],
 'djinn':[
 ('Chroma 2',2,'FAMAS | Djinn',3,(0,1),[('M4A1-S | Hyper Beast',0,1,4),('MAC-10 | Neon Rider',0,.45,2)]),
 ('CS20',5,'AUG | Death by Puppy',2,(0,.4),[('AWP | Wildfire',.01,.7,3),('FAMAS | Commemoration',0,.5,2)]),
 ('Prisma',3,'XM1014 | Incinegator',4,(.14,.65),[('Five-SeveN | Angry Mob',0,.7,2),('M4A4 | The Emperor',0,.8,3)])]
}


SPECS['xiang']=[
 ('Spectrum',2,'CZ75-Auto | Xiangliu',2,(0,.56),[('AK-47 | Bloodsport',0,.45,2),('USP-S | Neo-Noir',0,.7,2)]),
 *SPECS['djinn'][1:]]
SPECS['fowl']=[
 ('Breakout',2,'Five-SeveN | Fowl Play',2,(0,1),[('M4A1-S | Cyrex',0,.5,1),('P90 | Asiimov',0,.92,2)]),
 ('Dreams & Nightmares',1,'MP7 | Abyssal Apparition',2,(0,1),[('AK-47 | Nightwish',0,1,2),('MP9 | Starlight Protector',0,.8,2)]),
 ('Snakebite',1,'XM1014 | XOXO',2,(0,.9),[('M4A4 | In Living Color',0,.79,2),('USP-S | The Traitor',0,1,2)]),
 ('Glove',6,'P90 | Shallow Grave',2,(0,.75),[('M4A4 | Buzz Kill',0,.7,2),('SSG 08 | Dragonfire',0,.5,1)])]


def profile(code):
    prefix=ST if code in ('djinn','xiang','fowl') else ''
    def full(n,k):
        return prefix+n+' ('+target.GRADES[k]+')'
    spec=SPECS[code]
    inputs={full(n,k):(g,*limits) for g,c,n,k,limits,_ in spec}
    out={full(s,j):(g,a,b,j) for g,*_,ex in spec for s,a,b,j in ex}
    return dict(inputs=inputs,outputs=out,allocation={r[0]:r[1] for r in spec})


def amount(p,minimum=0.):
    if type(p) not in (int,float) or not minimum<=p<=1000000 or not math.isfinite(p):
        raise ValueError('invalid amount')
    return float(p)


def expense(paid,extra=0.):
    return .99+amount(extra)+sum(SITE+BUY*p+(BUY-.985*.99)*max(0.,5-p) for p in paid.values())


def ladder(p,book):
    if set(book)-p['outputs'].keys():
        raise ValueError('unexpected title')
    out={n:[amount(x,.001) for x in book.get(n,[])[:5]] for n in p['outputs']}
    if any(seq!=sorted(seq,reverse=True) for seq in out.values()):
        raise ValueError('unsorted book')
    return out


def weight(p,mix):
    size=Counter(g for g,*_ in p['outputs'].values())
    return {n:mix[g]/(10*size[g]) for n,(g,*_) in p['outputs'].items() if mix[g]}


def gross(p,mix,book):
    legs=weight(p,mix)
    return [sum(w*book[n][i] for n,w in legs.items()) if all(len(book[n])>i for n in legs)
            else None for i in range(5)]


def classify(net,floor_ok,peak):
    a,b,c=net[:3]
    if a is None:return 'missing'
    if a<=EPS:return 'negative_top'
    if c is None:return 'missing'
    if c<=EPS:return 'negative_depth'
    if b<1. or not floor_ok or peak>.45:return 'watch'
    return 'review'


@dataclass(frozen=True,order=True)
class Item:
    skin:str
    site:str
    raw:float
    price:int
    norm:int

    @property
    def key(self):
        return self.skin,self.raw

    def export(self):
        return [self.skin,self.site,self.raw,self.price/1000]


def item(p,row):
    name,site,w,price=row
    amount(price,.01)
    if abs(price*1000-round(price*1000))>1e-6:raise ValueError('quote precision')
    amount(w)
    k=target.GRADES.index(name.rsplit(' (',1)[1][:-1])
    if not target.EDGES[k]<=w<=1 or (k<4 and w>=target.EDGES[k+1]):raise ValueError('input grade')
    g,_,_,_,nw,_=target.material(p,name,w,site,price)
    w=struct.unpack('>f',struct.pack('>f',w))[0]
    return Item(name,site,w,round(price*1000),round(nw*UNIT))


def merge(rows):
    d={}
    for r in rows:
        if r.key not in d or r.price<d[r.key].price:d[r.key]=r
    return tuple(sorted(d.values(),key=lambda r:(r.price,r.norm,r.skin,r.site)))


class Budget(Exception):
    pass


class Work:
    def __init__(self,limit=2400000):
        self.left=limit

    def take(self,n):
        self.left-=n
        if self.left<0:raise Budget('partial search discarded')


def trim(states,lo,hi):
    """A sum w serves residual wear in [lo-w,hi-w). Two cheaper sums bracketing
    it cover that entire interval iff their difference is <= hi-lo. Compare only
    equal counts from the same processed prefix; future inventory is disjoint.
    """
    keep=[]
    known=[]
    for price,w,picks in sorted(states,key=lambda z:(z[0],z[1])):
        if w>=hi:continue
        j=bisect_left(known,w)
        if j<len(known) and known[j]==w:continue
        if j and (known[j-1]>=lo or (j<len(known) and known[j]-known[j-1]<=hi-lo)):
            continue
        known.insert(j,w)
        keep.append((price,w,picks))
    return tuple(keep)


ZERO=((0,0,()),)


def pieces(rows,maximum,lo,hi,work):
    layers=[ZERO]+[()] * maximum
    for j,r in enumerate(rows):
        for n in range(min(j+1,maximum),0,-1):
            work.take(len(layers[n])+len(layers[n-1]))
            extra=tuple((p+r.price,w+r.norm,z+(r,)) for p,w,z in layers[n-1])
            layers[n]=trim(layers[n]+extra,lo,hi)
    return layers


def join(x,y,lo,hi,work):
    work.take(len(x)*len(y))
    # Limit memory on pathological inputs. No truncated result is accepted.
    if len(x)*len(y)>150000:raise Budget()
    return trim(((p+q,w+v,a+b) for p,w,a in x for q,v,b in y),lo,hi)


def budget_for(paid,site,proceeds,extra):
    """Largest additional single-site spend at a fixed net return (floor inclusive)."""
    if proceeds is None:return None
    existing=paid.get(site,0.)
    other=expense({k:v for k,v in paid.items() if k!=site},extra)
    cash=proceeds-other-SITE
    max_total=cash/BUY if cash>=BUY*5 else (cash-5*(BUY-.985*.99))/(.985*.99)
    return max_total-existing


def split_limit(paid,anchors,proceeds,extra):
    """Conditional total at a fixed split across two sites for this exact basket."""
    if proceeds is None:return None
    total=sum(x.price for x in anchors)
    def cost(budget):
        parts=Counter(paid)
        for x in anchors:parts[x.site]+=budget*x.price/total
        return expense(parts,extra)
    if cost(0.)>proceeds:return None
    low,high=0.,proceeds+1.
    for _ in range(52):
        mid=(low+high)/2.
        if cost(mid)<=proceeds:low=mid
        else:high=mid
    return low


class Engine:
    """Inputs are simultaneous cleaned rows. No price/book carry across snapshots."""
    def __init__(self,code,rows,flex=True,limit=2400000,focus=None,six=False):
        self.code=code
        self.p=p=profile(code)
        self.names=list(p['inputs'])
        if focus is not None:
            self.names.remove(focus)
            self.names.insert(0,focus)
        self.core=self.names[0]
        self.lo,self.hi=[round(t*10*UNIT) for t in target.limits(p)]
        self.alloc={p['inputs'][n][0]:p['allocation'][p['inputs'][n][0]] for n in self.names}
        self.limit=limit
        self.cache={}
        self.builds=0
        self.hits=0
        self.refresh(rows)
        self.mixes=[]
        if six:
            if code!='fowl' or p['inputs'][self.core][0]!='Glove':
                raise ValueError('wrong six-P90 profile')
            # All six mixes share Glove as the tightest band at both ends.
            ranges={'Glove':(6,), 'Dreams & Nightmares':(2,3,4),
                    'Breakout':(0,1,2), 'Snakebite':(0,1,2)}
            self.mixes=[ns for ns in product(*(ranges[g] for g in self.alloc)) if sum(ns)==10]
            return
        for ns in product(*[range(max(1,n-1),n+2) if flex else [n] for n in self.alloc.values()]):
            if sum(ns)==10:
                self.mixes.append(ns)

    def refresh(self,rows):
        typed=[item(self.p,r) for r in rows]
        if len(typed)>4000:raise Budget()
        opts={(s,n):merge(r for r in typed if r.skin==n and (s=='both' or r.site==s))
              for s in ('W','Market','both') for n in self.names}
        if getattr(self,'opts',None)==opts:return False
        self.opts=opts
        self.unique=sum(len(opts['both',n]) for n in self.names)
        self.cache={k:v for k,v in self.cache.items() if all(opts[k[0],n]==rs for n,rs in k[1])}
        return True

    def _tables(self,site,work):
        key=site,tuple((n,self.opts[site,n]) for n in self.names[1:])
        if key not in self.cache:
            layers=[pieces(seq,max(v[j] for v in self.mixes),self.lo,self.hi,work)
                    for j,(_,seq) in enumerate(key[1],1)]
            table={}
            for ns in self.mixes:
                state=ZERO
                for col,n in sorted(zip(layers,ns[1:]),key=lambda z:len(z[0][z[1]])):
                    state=join(state,col[n],self.lo,self.hi,work)
                table[ns]=state
            self.cache[key]=table
            self.builds+=1
        else:self.hits+=1
        return self.cache[key]

    def quote(self,book,anchors=(),extra=0.,known=None):
        """Force zero, one, or two designated units; never count them twice."""
        amount(extra)
        p=self.p
        book=ladder(p,book)
        known=ladder(p,known or {})
        if any(len(known[n])>len(book[n]) or any(x>y for x,y in zip(known[n],book[n])) for n in known):
            raise ValueError('invalid buyer subset')
        if len(anchors)>2:raise ValueError('count')
        locked=tuple(item(p,z) for z in anchors)
        if any(x.skin!=self.core for x in locked) or len({x.key for x in locked})!=len(locked):
            raise ValueError('anchors')
        work=Work(self.limit)
        by_mix={}
        fixed_cost={}
        for site in ('W','Market','both'):
            if site!='both' and any(r.site!=site for r in locked):continue
            if any(not self.opts[site,n] and all(ns[j] for ns in self.mixes) for j,n in enumerate(self.names[1:],1)):continue
            if site=='both' and any(all(self.opts[site,n]==self.opts[x,n] for n in self.names)
                                    and all(r.site==x for r in locked) for x in ('W','Market')):continue
            seq=[x for x in self.opts[site,self.core] if x.key not in {r.key for r in locked}]
            m=max(v[0] for v in self.mixes)-len(locked)
            if m<0:continue
            base=pieces(seq,m,self.lo,self.hi,work)
            tables=self._tables(site,work)
            lw=sum(r.norm for r in locked)
            for ns,fill in tables.items():
                count=ns[0]-len(locked)
                if count<0 or not fill or not base[count]:continue
                best=None
                for price,w,chosen in base[count]:
                    if best and price+fill[0][0]>=best[0]:break
                    for q,v,combo in fill:
                        work.take(1)
                        if best and price+q>=best[0]:break
                        if self.lo<=w+v+lw<self.hi:
                            best=(price+q,chosen+combo+locked)
                            break
                if best is None:continue
                picks=best[1]
                paid=Counter()
                for r in picks:paid[r.site]+=r.price/1000
                cost=expense(paid,extra)
                # For any two-site assignment the sum of minimum asks plus
                # both fees lower-bounds the cost, ignoring unspent cash.
                lower=(.99+extra+2*SITE+BUY*sum(paid.values())) if site=='both' else cost
                fixed_cost[ns]=min(fixed_cost.get(ns,math.inf),lower)
                if ns not in by_mix or cost<by_mix[ns][0]:
                    by_mix[ns]=cost,picks
        results=[]
        for ns,(cost,picks) in by_mix.items():
            if len(picks)!=len({r.key for r in picks}) or len(picks)!=10:raise ArithmeticError('identity')
            mix=dict(zip(self.alloc,ns))
            if Counter(p['inputs'][r.skin][0] for r in picks)!=Counter(mix):raise ArithmeticError('count')
            mean=sum(r.norm for r in picks)/UNIT/10
            for n,(g,a,b,k) in p['outputs'].items():
                x=a+mean*(b-a)
                if not target.EDGES[k]<=x<target.EDGES[k+1] or min(abs(x-y) for y in target.EDGES[1:-1])<target.GUARD-1.e-10:
                    raise ArithmeticError('unsafe grade')
            legs=weight(p,mix)
            income=gross(p,mix,book)
            named=gross(p,mix,known)
            net=[q*SELL-cost if q is not None else None for q in income]
            peak=max(v*book[n][2] for n,v in legs.items())/income[2] if income[2] else None
            floor=income[2] is not None and min(book[n][2] for n in legs)*.9506*.98>=12
            action=classify(net,floor,peak)
            fixed=Counter()
            for r in picks[:10-len(locked)]:fixed[r.site]+=r.price/1000
            ceiling={}
            if locked:
                venue=locked[0].site
                def limit(index,goal):
                    amount_out=income[index]*SELL-goal if income[index] else None
                    if any(r.site!=venue for r in locked):return split_limit(fixed,locked,amount_out,extra)
                    return budget_for(fixed,venue,amount_out,extra)
                ceiling=dict(first_one=limit(0,1.),second_one=limit(1,1.),third_even=limit(2,0.))
            results.append(dict(mix=mix,mean=mean,net=net,known_third=named[2]*SELL-cost if named[2] else None,
                score=min(net[1]-1,net[2]) if net[2] is not None else None,peak=peak,floor=floor,
                action=action,cost=cost,lower=fixed_cost[ns],inputs=[r.export() for r in picks],caps=ceiling))
        def best(seq,key):
            return max(seq,key=key,default=None)
        complete=[z for z in results if z['score'] is not None]
        top=best([z for z in results if z['net'][0] is not None],lambda z:z['net'][0])
        third=best(complete,lambda z:z['net'][2])
        guarded=[z for z in complete if z['floor'] and z['peak']<=.45]
        risk=best(guarded,lambda z:z['score'])
        chosen=risk if risk and risk['action']=='review' else third or top
        certified=all(r['cost']-r['lower']<EPS for r in results)
        status='missing' if results and not chosen else 'unfilled' if not results else chosen['action']
        if not certified:status='refine_sites'
        upper=max((r['net'][0]+r['cost']-r['lower'] for r in results
                   if r['net'][0] is not None),default=None)
        plans=[r for r in results if r['net'][0] is not None and
               sum(x[0]==self.core for x in r['inputs'])>=2]
        preferred=best(plans,lambda r:r['net'][0])
        pair=sorted([x for x in preferred['inputs'] if x[0]==self.core],key=lambda x:-x[3])[:2] if preferred else []
        return dict(safe_third=best(guarded,lambda z:z['net'][2]),pair=pair,q1_upper=upper,action=status,conditional=bool(locked),unique=self.unique,feasible=len(results),
                    certified=certified,best=chosen,q1=top,q3=third,risk=risk,
                    policy_pass=bool(certified and risk and risk['action']=='review'),
                    diverse_pass=bool(certified and risk and risk['action']=='review'
                                      and (risk['known_third'] or 0.)>EPS))

    def inverse(self,book,wears,site='W',extra=0.):
        # With a minimum of $5 on the focus venue, spend above this point
        # contributes the same marginal cost to every possible completion.
        if len(wears) not in (1,2):raise ValueError('count')
        probe=[[self.core,site,w,5.] for w in wears]
        res=self.quote(book,probe,extra)
        levels={}
        for key in ('q1','risk'):
            r=res[key]
            if r is None:continue
            c=r['caps']
            cap=c['first_one'] if key=='q1' else min(c['second_one'],c['third_even'])
            levels[key]=dict(mix=r['mix'],cap=cap,caps=c,optimal=res['certified'] and cap>=5.,
                             fill=r['inputs'][:-len(probe)])
        return levels
