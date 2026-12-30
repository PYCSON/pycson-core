"""Decide on ten at the first cut. A screen is never a trade or an EV claim."""
from dataclasses import dataclass
from collections import Counter
from fractions import Fraction as F
import math,time,struct
import cue,join,verify as v,bands,exposure
from verify import check

@dataclass(frozen=True)
class Lot:
    key:str          # original local pseudonym, memory only
    family:int
    cost:int         # mills
    wear:F           # normalized float
    stable:bool
    bucket:tuple
    n:int
    paint:object
    since:int
    quote_since:int
    source:str
    seed:object=None
    cut_mills:int=0
    gated:bool=False

    @property
    def base(self):
        # A retained price cut consumes a supplement slot, never a second item.
        return self.stable and not self.cut_mills

def material(db,pin,cut,*,supplements=False):
    frames,tag=cue.material_hash(db,pin.seq)
    check(tag==pin.key and pin.end<=cut<=pin.end+30000)
    ae=frames[0][3]
    a,b=[join.read_frame('asks',row[5],row[6]) for row in (frames[0],frames[2])]
    names=dict(db.execute('select n,name from instrument'))
    events=db.execute('SELECT ms,lower(hex(item)),n,kind,mills,wear,delivery,paint FROM tape WHERE sid=? AND ms>? AND ms<=? ORDER BY ms,seq LIMIT 5001',
         (pin.sid,ae,cut)).fetchall()
    if len(events)>5000:raise cue.Stop('事件过多，保留为未知。')
    if any(k in join.BAD or k=='traffic' and not c for k,c in db.execute(
        'SELECT kind,value FROM health WHERE sid=? AND ms BETWEEN ? AND ?',(pin.sid,pin.end,cut))):
        raise cue.Stop('材料窗口出现中断。')
    # B is the baseline. Tape-only fills need a fresh explicit new event after B.
    # An orphan update never creates an item. Unknown supply cannot be promoted.
    blocked=set(); held=set(); current={};seen={};discard=Counter()
    for k,r in b.items():
        check(r[0] in names)
        if names[r[0]] not in join.SPECS:continue
        seen[k]=r[0]
        if not join.shape(r,names):discard['invalid_B']+=1;continue
        prior=a.get(k)
        retained=bool(prior and prior[0]==r[0] and prior[3:6]==r[3:6] and prior[6] in join.TRADE)
        if retained:held.add(k)
        current[k]=(list(r),pin.end,pin.end,'B')
    def conflict(r,n,p,w,d,paint):
        return (r[0]!=n or not v.number(p) or d not in join.TRADE or
            w is not None and struct.pack('f',w)!=struct.pack('f',r[3]) or
            paint is not None and r[4] is not None and paint!=r[4])
    for t,k,n,kind,p,w,d,paint in events:
        check(n in names and v.alias(k))
        if t<=pin.end:
            if k in held and (kind!='update' or conflict(b[k],n,p,w,d,paint)):held.remove(k)
            continue
        if k not in seen and names[n] not in join.SPECS:continue
        old=current.get(k)
        if k in blocked:continue
        if kind=='new' and k not in seen:
            seen[k]=n
            r=[n,k,p,w,paint,None,d]
            if not v.number(p) or type(w) not in (int,float) or not join.shape(r,names):
                blocked.add(k);discard['incomplete_arrival']+=1
            else:current[k]=(r,t,t,'tape')
        elif not old:
            blocked.add(k);discard['unanchored']+=1
        elif kind!='update' or conflict(old[0],n,p,w,d,paint):
            del current[k];blocked.add(k)
            discard['removed' if kind=='removed' else 'conflict']+=1
        else:
            r,born,quoted,src=old
            if r[2]!=p:quoted=t
            r[2]=p
            if paint is not None:r[4]=paint
            current[k]=(r,born,quoted,src)
    # Only the gated B/C/D path assigns roles. Reject a broken A identity
    # or its relabelled physical bucket rather than calling it a new fill.
    old_buckets={s[2:] for item in a.values() if (s:=join.shape(item,names))} if supplements else set()
    lots=[]
    for k,(r,born,quoted,src) in current.items():
        g,x,name,bits=join.shape(r,names)
        saving=0
        if supplements:
            if k in held:
                if join.shape(a[k],names)!=(g,x,name,bits):
                    discard['bad_anchor']+=1
                    continue
                saving=max(0,a[k][2]-r[2])
            elif k in a or (name,bits) in old_buckets:
                discard['ambiguous_return']+=1
                continue
        lots.append(Lot(k,g,r[2],x,k in held,(name,bits),r[0],r[4],
            ae if k in held else born,quoted,src,r[5],saving,supplements))
    return lots,dict(discarded=dict(discard),at_cut=cut,seen_rows=len(lots),
        distinct_buckets=len({r.bucket for r in lots}),retained_buckets=len({r.bucket for r in lots if r.stable}),
        tape_only_fills=sum(r.source=='tape' for r in lots))

def losses(db,pin,cut,until,locked):
    # No replacement. A price improvement never reduces the locked cost.
    check(cut<=until<=pin.end+30000)
    original={r.key:r for r in locked}
    now,_=material(db,pin,cut,supplements=any(r.gated for r in locked))
    same={r.key:r for r in now}
    lost={k:'late_correction' for k,r in original.items() if same.get(k)!=r}
    ev=db.execute('SELECT ms,lower(hex(item)),n,kind,mills,wear,delivery,paint FROM tape WHERE sid=? AND ms>? AND ms<=? ORDER BY ms,seq LIMIT 5001',
         (pin.sid,cut,until)).fetchall()
    if len(ev)>5000:raise cue.Stop('复查事件过多，不能判留存。')
    for t,k,n,kind,p,w,d,paint in ev:
        if k not in original or k in lost:continue
        r=original[k]
        if kind!='update':lost[k]='withdrawn_or_relisted'
        elif n!=r.n or d not in join.TRADE or not v.number(p):lost[k]='invalid'
        elif p>r.cost:lost[k]='price_rose'
        elif w is not None and struct.pack('f',w)!=r.bucket[1]:lost[k]='float_changed'
        elif paint is not None and r.paint is not None and paint!=r.paint:lost[k]='paint_changed'
    return lost

def survived(db,pin,cut,until,locked):
    lost=losses(db,pin,cut,until,locked)
    count=len({r.key for r in locked})
    return dict(original_count=count,not_invalidated=count-len(lost),
        causes=dict(Counter(lost.values())),replacement_allowed=False,through_ms=until)

class Incomplete(Exception):pass

class Finder:
    """Branch over distinct physical buckets, holding >=8 base lots. All pruning uses optimistic bounds."""
    def __init__(self,lots):
        self.rows=sorted(lots,key=lambda r:(r.family,r.cost,not r.base,r.key))
        self.n=len(lots);self.visits=0
        self.scale=math.lcm(*(r.wear.denominator for r in self.rows))
        self.ticks=[int(r.wear*self.scale) for r in self.rows]
        # Per family, independent min cost, min/max normalized wear, max retained
        # sums for k picks from each suffix. Ignore collisions in these bounds.
        self.tail=[None]*(self.n+1)
        base=[(0,0,0,0)]+[None]*9
        self.tail[-1]=[base,base]
        # Extra bound: cheapest suffix of k items containing >=1 supplement
        # listing. Ignores wear and collisions, hence never excludes a cheaper fit.
        self.with_new=[None]*(self.n+1)
        self.with_new[-1]=[[math.inf]*10 for _ in range(2)]
        for ix in range(self.n-1,-1,-1):
            r=self.rows[ix];w=self.ticks[ix]
            pair=self.tail[ix+1].copy(); prev=pair[r.family]; col=prev.copy()
            fresh=self.with_new[ix+1].copy()
            old=fresh[r.family];new_cost=old.copy()
            for k in range(1,10):
                if prev[k-1] is None:break
                a,b,c,d=prev[k-1];new=(a+r.cost,b+w,c+w,d+r.base)
                new_cost[k]=min(old[k],r.cost+(old[k-1] if r.base else a))
                if prev[k]:
                    p,q,s,t=prev[k];new=(min(new[0],p),min(new[1],q),max(new[2],s),max(new[3],t))
                col[k]=new
            fresh[r.family]=new_cost;self.with_new[ix]=fresh
            pair[r.family]=col;self.tail[ix]=pair
    def minimum(self,g,lo,hi,deadline,need=8,require_new=False,witness=False):
        check(1<=g<=9 and 0<=lo<hi<=1 and need in (8,9))
        low=math.ceil(lo*10*self.scale);high=math.ceil(hi*10*self.scale)
        best=10**22;chosen=None;used=set();stack=[]
        def go(i,a,b,cost,wear,stable):
            nonlocal best,chosen
            self.visits+=1
            if self.visits%256==1 and time.perf_counter()>deadline:raise Incomplete()
            if require_new and stable>9:return
            if a+b==0:
                if cost<best and low<=wear<high and stable>=need:
                    best=cost;chosen=tuple(stack)
                return
            while i<self.n:
                if witness and chosen is not None:return
                if i%256==0 and time.perf_counter()>deadline:raise Incomplete()
                x,y=self.tail[i][0][a],self.tail[i][1][b]
                if not x or not y:return
                if cost+x[0]+y[0]>=best or wear+x[1]+y[1]>=high or wear+x[2]+y[2]<low or stable+x[3]+y[3]<need:return
                if require_new and stable==10-a-b:
                    left,right=self.with_new[i]
                    if cost+min(left[a]+y[0],right[b]+x[0])>=best:return
                r=self.rows[i]
                if (a if r.family==0 else b) and r.bucket not in used:
                    stack.append(r);used.add(r.bucket)
                    go(i+1,a-(r.family==0),b-(r.family==1),cost+r.cost,wear+self.ticks[i],stable+r.base)
                    used.remove(r.bucket);stack.pop()
                i+=1
        go(0,g,10-g,0,0,0)
        return chosen

def rate(books,g,cost):
    if min(map(len,books))<5:return None
    ps=[[r['fen'] for r,m in book[:5]] for book in books]
    check(all(len(set(r['user'] for r,m in b))==len(b) for b in books))
    return after_removal([xs[1:5] for xs in ps],g,cost)

def after_removal(ladders,g,cost):
    # Already deduplicated, original strongest group already withdrawn.
    check(len(ladders)==4 and all(len(xs)==4 and xs==sorted(xs,reverse=True) for xs in ladders))
    net=[[v.payouts(p) for p in xs[1:4]] for xs in ladders]
    w=[F(g,20)]*2+[F(10-g,20)]*2
    revenue=[sum(t*x[j] for t,x in zip(w,net)) for j in range(3)]
    spend=(F(cost,1000)*F('1.039')+F('.35'))*v.CARRY
    val=[p-spend for p in revenue]; stress=[p-spend*F('1.01') for p in revenue]
    min12=min(x[1] for x in net)>=12
    ok=min12 and all(t*x[0] <= F('0.45')*(revenue[1]+t*(x[0]-x[1])) for t,x in zip(w,net))
    def line(x):return ok and x[0]>=1 and x[1]>0 and x[2]>=0
    def out(x):return [round(float(q),6) for q in x]
    return dict(pressure_234_usd=out(val),pressure_stress_234_usd=out(stress),
        controls_ok=ok,pressure_stage=val[1]>=-1 and ok,pressure_line=line(val),
        pressure_line_stress=line(stress),receipt_verified=False),val[1],stress[1]

def upper(books,g,cost):
    # For a subset of the first eligible buyer ladder, neither the raw third
    # nor the third after removal can exceed the raw third gross offer.
    # Relax withdrawal rounding UP to the proportional fee to bound net receipts
    # even at discontinuities. Also relax concentration and the 1% stress.
    weights=[F(g,20)]*2+[F(10-g,20)]*2
    spend=(F(cost,1000)*F('1.039')+F('.35'))*v.CARRY
    def optimistic(p):
        after=p-(15*p+999)//1000
        return (F(after,100)*F('.99')*F('.99')/v.FX-1)*F('.99')
    return sum(t*optimistic(b[2][0]['fen']) for t,b in zip(weights,books))-spend

def decide(lots,frozen,cut,seconds=.8,require_new=False,links=None,*,finder=None):
    if seconds<=0:return dict(status='undecided',complete=False),None
    deadline=time.perf_counter()+seconds
    f=Finder(lots) if finder is None else finder
    checks=feasible=0;best=None;high=None;pick=None
    info=dict(complete=False,stage_or_better=False,positive_claim=False,earliest_decision_ms=cut)
    try:
        for lo,hi,books in frozen:
            if min(map(len,books))<5:continue
            merged=links.reduce(books) if links is not None else books
            for g in range(1,10):
                if time.perf_counter()>deadline:raise Incomplete()
                checks+=1
                ids=f.minimum(g,lo,hi,deadline,require_new=require_new)
                if ids is None:continue
                feasible+=1
                cost=sum(r.cost for r in ids)
                model,third,stress=rate(books,g,cost)
                ub=upper(books,g,cost)
                high=ub if high is None else max(high,ub)
                alt=rate(merged,g,cost) if merged!=books else (model,third,stress)
                # Require both underlying and merged ladders to clear each threshold.
                # No positive evidence is created by a shop tag or later read.
                joint=alt[0] if alt else None
                flags=tuple(bool(model[k] and joint and joint[k]) for k in
                    ('pressure_line_stress','pressure_line','pressure_stage'))
                priority=(*flags,bool(joint),min(stress,alt[2]) if alt else stress,-cost)
                if best is None or priority>best:
                    best=priority;pick=ids
                    x=sum(r.wear for r in ids)/10
                    info['pressure_example']=dict(gallery=g,cs20=10-g,face_mills=cost,
                        retained=sum(r.stable for r in ids),
                        base_count=sum(r.base for r in ids),
                        repriced_count=sum(r.cut_mills>0 for r in ids),
                        cut_saving_mills=sum(r.cut_mills for r in ids),
                        has_one_or_two_supplements=sum(r.base for r in ids) in (8,9),
                        support_plan={10:'10+0',9:'9+1',8:'8+2'}[sum(r.base for r in ids)],
                        normalized_mean=str(x),band=[str(lo),str(hi)],
                        shortest_observed_ms=min(cut-r.since for r in ids),
                        shortest_quote_age_ms=min(cut-r.quote_since for r in ids),
                        rows=[dict(family=r.family,mills=r.cost,normalized=str(r.wear),seen_in_A_and_B=r.stable,
                                  source=r.source,cut_mills=r.cut_mills,age_ms=cut-r.since,quote_age_ms=cut-r.quote_since) for r in ids],
                        **model)
                    if links is not None:
                        info['pressure_example'].update(identity_pressure=joint,identity_depth=list(map(len,merged)),
                            shop_coverage_complete=links.covered(books))
    except Incomplete:
        info.pop('pressure_example',None)
        info.update(status='undecided',visited=f.visits)
        return info,None
    info.update(complete=True,plans_checked=checks,wear_feasible=feasible,visited=f.visits)
    if high is None:info['status']='no_ten'
    else:
        info['optimistic_third_upper_usd']=math.ceil(high*1000000)/1000000
        info['stage_or_better']=info['pressure_example']['pressure_stage']
        info['status']='below_stage_even_relaxed' if high< -1 else 'recheck'
    return info,pick
