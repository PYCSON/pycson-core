"""Procurement replay. Use the first panel alone to select commitments.
Earlier listings and public sales do not imply inventory. No network calls.
"""
from collections import Counter
from dataclasses import replace
from datetime import timedelta,date
import json
import math
from itertools import combinations_with_replacement
from pathlib import Path
import sys

import numpy as np
from scipy.optimize import milp, LinearConstraint, Bounds
from scipy.sparse import coo_matrix
import venue315 as v

i,s=v.i,v.s
LATE=v.DAY
EARLY=LATE-timedelta(days=1)
D,G,S,B='Dreams & Nightmares','Glove','Snakebite','Breakout'
MIXES={'3322':{D:3,G:3,S:2,B:2},'532':{D:5,B:3,G:2},'37':{D:3,S:7}}
GROUPS={D,G,S,B}


def pay(x):
    return x.face_usd*(1.028 if x.marked else 1.02)*i.r.carry((LATE-x.day).days)


def bounds(mix,book):
    if sum(mix.values())!=10 or any(type(q)!=int or q<1 for q in mix.values()):
        raise ValueError('ten slots')
    groups=s.groups(book)
    lo=max(groups[k][0] for k in mix)
    hi=min(groups[k][1] for k in mix)
    if any(len(groups[k][2])!=2 for k in mix):
        raise ValueError('output pairs only')
    if hi<=lo:
        raise ValueError('disjoint bands')
    weights={n:a/20 for k,a in mix.items() for n in groups[k][2]}
    prices=v.order_depth(book)
    income=[v.score(weights,prices,0,j) for j in (2,3,4)]
    if None in income or min(prices[n][2][0] for n in weights)<12:
        raise ValueError('incomplete or thin book')
    if max(w*prices[n][2][0] for n,w in weights.items())>.45*income[1]:
        raise ValueError('concentration')
    return lo,hi,income


def solve(rows,mix,book,held=(),cap=None,discount_groups=None):
    """Minimize landed cost. Time-stamped rows are alternatives, never additive
    quantities if the displayed wear intervals overlap for the same item name.
    """
    lo,hi,income=bounds(mix,book)
    if cap is not None and (type(cap)!=int or not 0<=cap<=10):
        raise ValueError('cap')
    if discount_groups is None:
        discount_groups={}
    if not set(discount_groups)<=set(mix) or any(not 0<=k<1 for k in discount_groups.values()):
        raise ValueError('discount')
    held=list(held)
    seq=held+[x for x in rows if x.group in mix]
    if len(seq)<10 or any(x.group not in mix for x in held):
        return None
    if any(x.day>LATE or x.day<LATE-timedelta(days=6) or x.venue not in ('proxy','public') for x in seq):
        raise ValueError('date or venue')
    mat=[]; lower=[]; upper=[]
    def add(row,lb,ub):
        mat.extend((len(lower),j,a) for j,a in row if a)
        lower.append(lb); upper.append(ub)
    for g,k in mix.items():
        add(((j,1) for j,x in enumerate(seq) if x.group==g),k,k)
    if cap is not None:
        add(((j,1) for j,x in enumerate(seq) if x.day<LATE),0,cap)
    for idx in s.conflicts(seq):
        add(((j,1) for j in idx),0,1)
    add(((j,1e4*(x.wear-x.uncertainty)) for j,x in enumerate(seq)),1e5*lo,np.inf)
    add(((j,1e4*(x.wear+x.uncertainty)) for j,x in enumerate(seq)),0,1e5*hi-1e-5)
    c=[pay(x)*(1.-discount_groups.get(x.group,0.)) for x in seq]
    a,b,d=zip(*mat)
    matrix=coo_matrix((d,(a,b)),shape=(len(upper),len(seq))).tocsc()
    lb=np.zeros(len(seq))
    lb[:len(held)]=1
    r=milp(c,integrality=1,bounds=Bounds(lb,1.),constraints=LinearConstraint(matrix,lower,upper),
           options={'mip_rel_gap':0.})
    if r.status==2:
        return None
    if not r.success:
        raise ArithmeticError('indeterminate solver result')
    picks=[x for x,y in zip(seq,r.x) if y>.5]
    mean=sum(x.wear for x in picks)/10
    err=sum(x.uncertainty for x in picks)/10
    replay=sum(x.day<LATE for x in picks)
    if (Counter(x.group for x in picks)!=mix or list(s.conflicts(picks))
        or mean-err<lo-1e-10 or mean+err>=hi or picks[:len(held)]!=held
        or (cap is not None and replay>cap)):
        raise ArithmeticError('infeasible invoice')
    total=sum(pay(x)*(1.-discount_groups.get(x.group,0.)) for x in picks)
    if abs(total-r.fun)>1e-6:
        raise ArithmeticError('invoice mismatch')
    return dict(cost=total,early=replay,mean=mean,room=min(mean-err-lo,hi-mean-err),
                face_breakout=sum(x.face_usd for x in picks if x.group==B),
                rest=sum(pay(x) for x in picks if x.group!=B),
                sales=sum(x.marked for x in picks),sources=dict(Counter(x.source for x in picks)),
                materials=dict(Counter(x.title for x in picks)),
                net=[q-total for q in income]),picks


def early_policy(early,mix,book):
    """Rank the first basket by the extra cost of replacing each selected unit.
    Later inventory, later bids and later prices cannot affect this ordering.
    """
    if any(x.day!=EARLY or x.marked for x in early):
        raise ValueError('future data or historical sale')
    first=solve(early,mix,book)
    if first is None:
        return None
    a,picks=first
    def penalty(item):
        alt=solve([x for x in early if not x.overlaps(item)],mix,book)
        return np.inf if not alt else alt[0]['cost']-a['cost']
    priority=sorted(picks,key=lambda x:(-round(penalty(x),8),x.title,x.raw,x.source))
    return a,priority


def brief(r):
    return r[0] if r is not None else None


def replay(early,late,mix,book):
    if any(x.day!=LATE or x.marked for x in late):
        raise ValueError('late panel')
    start=early_policy(early,mix,book)
    end=brief(solve(late,mix,book))
    if start is None or end is None:
        return None
    first,picks=start
    out={'early':first,'immediate':first['cost']*s.HOLD/i.r.carry(1),'late':end,
         'income':bounds(mix,book)[2],'steps':{}}
    for count in (1,2,4,8,10):
        chosen=brief(solve(late,mix,book,held=picks[:count]))
        oracle=brief(solve(early+late,mix,book,cap=count))
        if chosen and (not oracle or oracle['cost']>chosen['cost']+1e-6):
            raise ArithmeticError('hindsight bound')
        def entry(x):
            if x is None:
                return None
            return dict(x,saved_vs_late=1-x['cost']/end['cost'],
                        saved_vs_early=1-x['cost']/first['cost'])
        out['steps'][count]=dict(locked=entry(chosen),oracle=entry(oracle))
    return out


def load_panels(schema,baseline,added,inputs,common=False):
    gr={x.name:x.group for x in baseline}
    def raw(src,day):
        valid=[r for r in src if gr.get(r[0].rsplit(' (',1)[0]) in GROUPS]
        return [replace(x,day=day) for x in v.intake(valid,gr,schema,{'LIS','Land','Bandit'})]
    def clean(xs,prev=()):
        return i.unique_to(xs,prev)[0]
    first=raw(inputs['early'],EARLY)+[x for x in added if x.group in GROUPS]
    last=raw(inputs['late'],LATE)
    plus=raw(inputs['extra'],LATE)
    sales=[i.parse(r,gr,schema,LATE,True) for r in inputs['sales']
           if gr.get(r[0].rsplit(' (',1)[0]) in GROUPS and
            0<=(LATE-date.fromisoformat(r[4])).days<=6]
    if any(x.source=='Bandit' for x in first+last) or any(x.source!='Bandit' for x in plus):
        raise ValueError('source assignment')
    if common:
        keys=lambda seq:{(x.source,x.title) for x in seq}
        both=keys(first)&keys(last)
        return tuple(clean([x for x in seq if (x.source,x.title) in both]) for seq in (first,last))+(len(both),)
    new=clean(plus,last)
    stats=dict(first=len(first),first_unique=len(clean(first)),late=len(last),
               late_unique=len(clean(last)),extra=len(plus),extra_nonoverlap=len(new),
               expanded=len(clean(last+plus)),prior_prints=len(clean(sales,first+last+plus)))
    return clean(first),clean(last),new,clean(last+plus),clean(sales,first+last+plus),stats


def thresholds(income,rest,unit):
    ceiling=min(income[0]-1,income[1])
    return [math.floor(((p-rest)/unit-1e-9)*100)/100 for p in (ceiling,min(ceiling,income[2]))]


def split(early,late,book):
    """Identify the eight-unit effect at the same two target offers.
    Separately, lock the eight non-Breakout units chosen on day one.
    """
    mix=MIXES['3322']
    income=bounds(mix,book)[2]
    one,two=(solve(panel,mix,book)[1] for panel in (early,late))
    pair=[x for x in two if x.group==B]
    old=[x for x in one if x.group!=B]
    def result(sol):
        if not sol:
            return None
        r,picks=sol
        if sum(x.group==B for x in picks)!=2 or any(x.day!=LATE for x in picks if x.group==B):
            raise ArithmeticError('late pair required')
        unit=1.02*s.HOLD
        paid=r['face_breakout']*unit
        return dict(r,ceiling=thresholds(income,r['rest'],unit),
                    net20=[y+.2*paid for y in r['net']])
    a,b=([x for x in panel if x.group!=B] for panel in (early,late))
    out={k:result(solve(panel,mix,book,held=pair,cap=cap))
         for k,panel,cap in [('late',b,0),('earlier',a,8),('two',a+b,2),('any',a+b,8)]}
    out['precommit8']=result(solve([x for x in late if x.group==B],mix,book,held=old))
    return out


def floors(rows,market,schema):
    """Optimistic face prices by grade including listings without item wear.
    No proxy here is an additional unit of available supply.
    """
    groups={x.name:x.group for x in rows}
    prices={}
    for x in rows:
        prices[x.title]=min(x.face_usd,prices.get(x.title,math.inf))
    for info in market:
        title=info['title']
        if groups.get(title.rsplit(' (',1)[0]) not in GROUPS:
            continue
        for _,n,p in info['prices']:
            if n>0 and .001<=p<1e6:
                prices[title]=min(p,prices.get(title,math.inf))
    options=[]
    for title,p in sorted(prices.items()):
        name,grade=title.rsplit(' (',1)
        k=s.rv.L.ro.GRADES.index(grade[:-1])
        a,b=s.rv.L.ro.EDGES[k:k+2]
        m,h=schema[name]
        lo,hi=max(0.,(a-m)/(h-m)),min(1.,(b-m)/(h-m))
        if not 0<=lo<hi<=1:
            raise ValueError('grade outside item range')
        options.append((title,groups[name],lo,hi,p))
    return options


def eligible(book):
    out=[]
    for names in combinations_with_replacement([D,G,S,B],10):
        mix=dict(Counter(names))
        try:
            lo,hi,income=bounds(mix,book)
        except ValueError as err:
            if str(err) not in ('concentration','disjoint bands','incomplete or thin book'):
                raise
            continue
        out.append((mix,lo,hi,income))
    return out


def frontier(rows,options,mixes,slots,rank=3,rate=0.,guard=False,anchor=None,unit_price=pay):
    """Choose one eligible mix. Allow at most slots hypothetical new pieces at
    minimum observed prices. Duplicate floor quotes are permitted deliberately.
    Their wear can be anywhere in the grade, including its endpoints.
    Optimistic upper bound only. Observed pieces keep their uncertainty bands.
    """
    if not mixes or rank not in (3,4) or not 0<=rate<1 or type(slots)!=int or not 0<=slots<=2:
        raise ValueError('scenario')
    if any(x.marked or x.day not in (EARLY,LATE) for x in rows):
        raise ValueError('no sale prints in the measured pool')
    # A guaranteed interval for two external Fowl Play pieces. Remove all
    # Breakout offers from the measured inputs to avoid any anchor collision.
    if unit_price is not pay and (slots or anchor or options):
        raise ValueError('measured baskets only')
    offset=0
    amin=amax=0.
    if anchor is not None:
        amin,amax=anchor
        if (not .30<=amin<=amax<=.76 or any(x.group==B for x in rows)
            or slots or options or any(mx.get(B)!=2 for mx,*_ in mixes)):
            raise ValueError('invalid pair')
        offset=2
    n=len(rows)
    m=n+len(options)
    total=m+len(mixes)
    mat=[]; lower=[]; upper=[]
    def add(line,lb,ub):
        mat.extend((len(lower),j,a) for j,a in line if a)
        lower.append(lb); upper.append(ub)
    add(((j,1) for j in range(m,total)),1,1)
    add(((j,1) for j in range(n,m)),0,slots)
    groups=[x.group for x in rows]+[x[1] for x in options]
    for g in (D,G,S,B):
        add([(j,1) for j,group in enumerate(groups) if g==group]+
            [(m+j,-mx.get(g,0)) for j,(mx,*_) in enumerate(mixes)],-offset if g==B else 0,-offset if g==B else 0)
    for indices in s.conflicts(rows):
        add(((j,1) for j in indices),0,1)
    # A possible chosen wear for the missing pieces must satisfy both sides
    # simultaneously. The two inequalities test intersection of sum intervals.
    left=[x.wear-x.uncertainty for x in rows]+[x[3] for x in options]+[-10*x[1] for x in mixes]
    right=[x.wear+x.uncertainty for x in rows]+[x[2] for x in options]+[-10*x[2] for x in mixes]
    add(enumerate(np.array(left)*1e4),-amin*1e4,np.inf)
    add(enumerate(np.array(right)*1e4),-np.inf,-amax*1e4-(1e-5 if anchor else 0.))
    # If measured uncertainty alone spans the whole target interval, the
    # relaxation is still an upper bound. For this dataset the gap is ample.
    cost=[unit_price(x) for x in rows]+[x[4]*1.02*s.HOLD*(1-rate) for x in options]
    def target(inc):
        return min(inc[0]-1,inc[rank-2]) if guard else inc[rank-2]
    c=cost+[-target(x[3]) for x in mixes]
    a,b,d=zip(*mat)
    matrix=coo_matrix((d,(a,b)),shape=(len(upper),total)).tocsc()
    h=np.ones(total)
    h[n:m]=slots
    r=milp(c,integrality=1,bounds=Bounds(0,h),constraints=LinearConstraint(matrix,lower,upper),
           options={'mip_rel_gap':0.})
    if r.status==2:
        return None
    if not r.success:
        raise ArithmeticError('optimizer failed')
    result=np.rint(r.x).astype(int)
    if any(result<0) or any(result>h) or sum(result[m:])!=1 or sum(result[n:m])>slots:
        raise ArithmeticError('invalid quantities')
    mix,lo,hi,income=mixes[int(np.argmax(result[m:]))]
    used=[x for j,x in enumerate(rows) if result[j]]
    extra=[o for j,o in enumerate(options) for _ in range(result[n+j])]
    invoice=sum(unit_price(x) for x in used)+sum(o[4] for o in extra)*1.02*s.HOLD*(1-rate)
    if (Counter(x.group for x in used)+Counter(y[1] for y in extra)+Counter({B:offset})!=mix or list(s.conflicts(used))
        or sum(x.wear-x.uncertainty for x in used)+sum(o[3] for o in extra)+amin<10*lo-1e-8
        or sum(x.wear+x.uncertainty for x in used)+sum(o[2] for o in extra)+amax>10*hi+1e-8
        or abs(target(income)-invoice+r.fun)>1e-6):
        raise ArithmeticError('invalid frontier')
    details={}
    if anchor is not None:
        if sum(x.wear+x.uncertainty for x in used)+amax>=10*hi:
            raise ArithmeticError('open wear boundary')
        details=dict(anchor=[amin,amax],ceiling=thresholds(income,invoice,1.02*s.HOLD))
    if extra:
        base=sum(pay(x) for x in used)
        unit=1.02*s.HOLD
        details=dict(base=base,ceiling=thresholds(income,base,unit),
                     min_sum=max(sum(x[2] for x in extra),10*lo-sum(x.wear-x.uncertainty for x in used)),
                     max_sum=min(sum(x[3] for x in extra),10*hi-sum(x.wear+x.uncertainty for x in used)),
                     floor=sum(x[4] for x in extra))
    return dict(**details,mix=mix,cost=invoice,net=[p-invoice for p in income],score=target(income)-invoice,
                bound=-float(r.mip_dual_bound),measured=dict(Counter(x.title for x in used)),
                hypothetical=dict(Counter(x[0] for x in extra)),rate=rate)


def curve(rows,mixes,schema):
    """Ten-slot net before paying the anchored pair is money available to
    fund it. Each eight-unit choice has to cover the ENTIRE stated interval.
    The two new units must be distinct and externally checked before use.
    """
    name='StatTrak™ Five-SeveN | Fowl Play'
    if tuple(schema[name])!=(0.,1.):
        raise ValueError('pair normalization')
    inputs=[x for x in rows if x.group!=B]
    choices=[m for m in mixes if m[0].get(B)==2]
    raw=[x for x in rows if x.name==name and x.title.endswith(' (Field-Tested)')]
    result=[]
    for k in range(30,76,2):
        a,b=k/100,(k+2)/100
        pairs=[x.face_usd+y.face_usd for j,x in enumerate(raw) for y in raw[:j]
               if not x.overlaps(y) and a<=x.raw+y.raw<b]
        q=dict(lo=a,hi=b,pairs=len(pairs),face=min(pairs) if pairs else None)
        for r in (3,4):
            point=frontier(inputs,[],choices,0,rank=r,guard=True,anchor=(a,b))
            q[str(r)]=point
        result.append(q)
    return result


def friction(rows,mixes):
    """Keep route eligibility fixed. Report face-to-face gross margin,
    the 6% sensitivity, and the best common ten-unit discount to break even.
    For the ratio, solve a sequence of linear objectives. At optimum the best
    surplus over all baskets is zero after applying the candidate rate.
    """
    gross=[(mix,lo,hi,[(p+s.C.fixed)/s.C.sell for p in inc])
           for mix,lo,hi,inc in mixes]
    result={}
    for rank in (3,4):
        bare=frontier(rows,[],gross,0,rank,unit_price=lambda x:x.face_usd)
        def test(d,guard):
            return frontier(rows,[],mixes,0,rank,guard=guard,unit_price=lambda x:(1-d)*pay(x))
        six=test(.06,False)
        d=0.
        for _ in range(15):
            current=test(d,True)
            if current['score']>=-1e-7 and (d==0 or current['bound']<=1e-6):
                break
            orig=current['cost']/(1-d)
            d-=current['score']/orig
            if not 0<=d<1:
                raise ArithmeticError('impossible discount')
        else:
            raise ArithmeticError('no ratio convergence')
        result[rank]=dict(gross=bare,six=six,break_even=d,at_limit=current)
    return result


def joint(rows,book,base,rank,pair=.20,earlier=()):
    """Eight pay 1-base, two pay 1-pair, both relative to original asks."""
    if (rank not in (3,4) or not 0<=base<pair<1 or
        any(x.marked or x.day!=LATE or x.venue!='proxy' for x in rows)):
        raise ValueError('joint scenario')
    ladder=v.order_depth(book)
    net={n:[p/s.C.sell for p,_ in seq] for n,seq in ladder.items() if len(seq)>=4 and seq[2][0]>=12}
    pool=[replace(x,face=x.face_usd*1.02*(1-base)) for x in rows]
    discount=1-(1-pair)/(1-base)
    z,picks=s.solve(pool,net,rank=rank,guard=True,discount=(2,discount))
    income=bounds(z['mix'],book)[2]
    eight=sum(pay(x) for x in picks if not x.marked)
    two=sum(x.face_usd for x in picks if x.marked)*1.02*s.HOLD
    total=eight*(1-base)+two*(1-pair)
    if (abs(z['cost']-s.C.fixed-total)>1e-6 or sum(x.marked for x in picks)!=2
        or list(s.conflicts(picks))):
        raise ArithmeticError('joint invoice')
    pinned={}
    if earlier and z['mix'].get(B)==2 and all(x.group==B for x in picks if x.marked):
        anchors=[replace(x,face=x.face_usd*1.02,marked=False) for x in picks if x.marked]
        pool=[x for x in list(earlier)+list(rows) if x.group!=B]
        for cap in (0,1,2,8):
            q,_=solve(pool,z['mix'],book,held=anchors,cap=cap)
            if not cap and abs(q['rest']-eight)>1e-6:
                raise ArithmeticError('pinned basket')
            pinned[cap]=dict(eight=q['rest'],retained=q['early'],saving=1-q['rest']/eight,
                             pair_only=[p+two*pair for p in q['net']])
    return dict(base=base,pair=pair,before_eight=eight,before_two=two,cost=total,pinned=pinned,
                mix=z['mix'],net=[p-total for p in income],materials=z['materials'],
                discounted=dict(Counter(x.title for x in picks if x.marked)))


def summarize(schema,book,baseline,added,data,market):
    import pricegate315 as pg
    a,l,j,z,sales,stats=load_panels(schema,baseline,added,data)
    ac,zc,n=load_panels(schema,baseline,added,data,True)
    options=floors(a+z+sales,market,schema)
    mixes=eligible(book)
    stats.update(common_keys=n,common_early=len(ac),common_late=len(zc),
                 eligible=len(mixes),titles=len(options))
    out=dict(stats=stats,asof=LATE.isoformat(),fixed_book=EARLY.isoformat(),
             floors={row[0]:row[4] for row in options},timing={},split=split(a,z,book),
             frontier={},measured_discounts={})
    def price(q):
        return q[0]['cost'] if q else None
    for label,mix in MIXES.items():
        r=replay(a,z,mix,book)
        def compact(panel):
            return price(solve(panel,mix,book))
        r.update(before_extra=compact(l),independent_only=compact(l+j),
                 common={'early':compact(ac),'late':compact(zc),'both':compact(ac+zc)},
                 with_prints=brief(solve(a+z+sales,mix,book)))
        out['timing'][label]=r
    for label,universe in [('all',mixes)]+[(k,[e for e in mixes if e[0]==mx])
                                          for k,mx in MIXES.items() if k!='37']:
        q={}
        for rank in ([3,4] if label=='all' else [3]):
            for slots,rate in [(0,0),(1,0),(2,0),(2,.20)]:
                if not slots and label!='all':
                    continue
                name=f'r{rank}_n{slots}_d{int(100*rate)}'
                q[name]=frontier(z,options,universe,slots,rank,rate)
        if label=='all':
            # Tighter sensitivity. The optimistic replacement must stay in
            # this day's observed wear envelope; prices are still hypothetical.
            observed=[]
            for title,g,lo,hi,p in options:
                pool=[x for x in z if x.title==title]
                if pool:
                    observed.append((title,g,min(x.wear-x.uncertainty for x in pool),
                                     max(x.wear+x.uncertainty for x in pool),p))
            for rank in (3,4):
                q[f'r{rank}_envelope20']=frontier(z,observed,mixes,2,rank,.20)
                q[f'r{rank}_hindsight']=frontier(a+z,[],mixes,0,rank)
        out['frontier'][label]=q
    out['joint']={f'r{rank}_base{points}':joint(z,book,points/100,rank,earlier=a if points==6 else ())
                  for rank in (3,4) for points in (4,6)}
    out['friction']={'late':friction(z,mixes),'hindsight':friction(a+z,mixes)}
    out['curve']=curve(z,mixes,schema)
    ladder=v.order_depth(book)
    net={n:[p/s.C.sell for p,_ in seq] for n,seq in ladder.items() if len(seq)>=4 and seq[2][0]>=12}
    for rank in (3,4):
        for slots in (1,2):
            out['measured_discounts'][f'r{rank}_n{slots}']=pg.discount(z,net,slots,rank)
    return out


if __name__=='__main__':
    market=json.loads(Path(sys.argv.pop()).read_text(encoding='utf-8-sig'))
    data=json.loads(Path(sys.argv.pop()).read_text(encoding='utf-8-sig'))
    _,schema,book,baseline,added,_,_,_=i.inputs()
    print(json.dumps(summarize(schema,book,baseline,added,data,market),
                     ensure_ascii=False,indent=1,allow_nan=False))
