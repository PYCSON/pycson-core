"""Fixed 3/3/2/2 cash and wallet acquisition. Read-only, local data.
Direct pair-level evidence, conditional price screens and historical anchors
are kept separate. A marketplace minimum NEVER becomes a verified item.
"""
from collections import Counter
from dataclasses import dataclass
import json
from pathlib import Path
import sys

from scipy.optimize import milp, LinearConstraint, Bounds
from scipy.sparse import coo_matrix
import numpy as np

import timing315 as t
s,i,v=t.s,t.i,t.v
MIX=t.MIXES['3322']
WALLETS={"W","Market"}
PRICE=1.02*s.HOLD
SHORT={'FN':0,'MW':1,'FT':2,'WW':3,'BS':4}
ALIASES={'LIS':'lis-skins.com','Land':'skin.land','SIH':'sih.market','SIH-BR':'sih.market',
         'buycs2-BR':'buycs2','SkinSwap':'skinswap.com','haloskins':'haloskins.com'}
DOMESTIC={'www.ecosteam.cn','www.youpin898.com','www.c5game.com','www.uuskins.com',
          'www.igxe.cn','buff.163.com'}


@dataclass(frozen=True)
class Floor:
    group:str
    title:str
    source:str
    price:float
    count:int
    low:float
    high:float


def markets(records,groups,schema):
    chosen={}
    for name,g,site,p,n in records:
        key='StatTrak™ '+name
        if groups.get(key) not in MIX or g not in SHORT or type(n)!=int or n<1:
            raise ValueError('category/quantity')
        if type(p) not in (float,int) or not .001<=p<=1e5 or not site:
            raise ValueError('site price')
        a,b=schema[key]
        k=SHORT[g]
        lo,hi=s.rv.L.ro.EDGES[k:k+2]
        l,h=max(0.,(lo-a)/(b-a)),min(1.,(hi-a)/(b-a))
        if l>=h:
            raise ValueError('empty grade')
        title=key+' ('+s.rv.L.ro.GRADES[k]+')'
        if (title,site) in chosen:
            raise ValueError('duplicated minimum')
        chosen[title,site]=Floor(groups[key],title,site,p,n,l,h)
    return list(chosen.values())


def price(rows,floors,book,*,max_floors=10,minimum_floors=0,per_quote=1,per_site=0.,fixed=(),
          cut_pair=0.,cut_eight=0.,only_base=False,site_limit=None,observation_day=t.LATE):
    """Cheapest robust basket for measured quotes. Unknown-wear entries give
    an optimistic bound under arbitrary grade wear. Charge each wallet once.
    Optional fixed rows stay in the basket at their original price and wear.
    """
    if (not 0<=cut_pair<1 or not 0<=cut_eight<1 or not 0<=per_site<=100
        or type(max_floors)!=int or not 0<=max_floors<=10
        or type(minimum_floors)!=int or not 0<=minimum_floors<=max_floors
        or type(per_quote)!=int or not 1<=per_quote<=10):
        raise ValueError('scenario')
    seq=list(fixed)+list(rows)
    if any(x.marked or x.day!=observation_day or x.group not in MIX or x.venue not in ('proxy','W','Market')
           or not .001<=x.face_usd<=1e5 or not 0<=x.wear-x.uncertainty<=x.wear+x.uncertainty<=1
           for x in seq):
        raise ValueError('measured row')
    lo,hi,income=terms(book)
    m=len(seq)
    lots=seq+list(floors)
    n=len(lots)
    if not lots:
        return None
    if any(x.group not in MIX or x.source in WALLETS and (j>=m or x.venue!=x.source)
           or j<m and x.venue in WALLETS and x.source!=x.venue for j,x in enumerate(lots)):
        raise ValueError('source')
    sites=sorted(set(x.source for x in lots))
    flags=[site for site in sites if site in WALLETS or per_site or site_limit is not None]
    flags={site:n+j for j,site in enumerate(flags)}
    slack={site:n+len(flags)+j for j,site in enumerate(sorted(WALLETS & set(flags)))}
    size=n+len(flags)+len(slack)
    lb=np.zeros(size); ub=np.ones(size)
    ub[list(slack.values())]=s.C.min_in
    lb[:len(fixed)]=1.
    for j,x in enumerate(floors,m):
        ub[j]=min(x.count,per_quote) if not only_base or x.group!=t.B else 0.
    integral=np.ones(size)
    integral[list(slack.values())]=0
    def face(j,x):
        return (x.face_usd if j<m else x.price)*(1-(cut_pair if x.group==t.B else cut_eight))
    c=np.zeros(size)
    for j,x in enumerate(lots):
        c[j]=face(j,x)*(s.C.buy if x.source in WALLETS else PRICE)
    for site,k in flags.items():
        c[k]=s.C.site if site in WALLETS else per_site
    c[list(slack.values())]=s.C.residual
    mat=[]; lower=[]; upper=[]
    def add(terms,low=-np.inf,high=np.inf):
        mat.extend((len(lower),j,a) for j,a in terms if a)
        lower.append(low);upper.append(high)
    for g,q in MIX.items():
        add(((j,1) for j,x in enumerate(lots) if x.group==g),q,q)
    add(((k,1) for k in range(m,n)),low=minimum_floors,high=max_floors)
    for clique in s.conflicts(seq):
        add(((j,1) for j in clique),high=1)
    # Leave another 1e-7 in the average at the open upper boundary.
    # Measured intervals are uncertain. A missing float may choose its
    # most helpful point. The upper endpoint for a grade is relaxed.
    add([(j,1e4*(x.wear-x.uncertainty)) for j,x in enumerate(seq)]
        +[(j,1e4*x.high) for j,x in enumerate(floors,m)],low=1e5*lo)
    add([(j,1e4*(x.wear+x.uncertainty)) for j,x in enumerate(seq)]
        +[(j,1e4*x.low) for j,x in enumerate(floors,m)],high=1e5*hi-.01)
    for site,k in flags.items():
        ids=[j for j,x in enumerate(lots) if x.source==site]
        add([(j,1) for j in ids]+[(k,-10)],high=0)
        add([(j,1) for j in ids]+[(k,-1)],low=0)
        if site in WALLETS:
            add([(j,face(j,lots[j])*s.C.spend) for j in ids]+[(slack[site],1),(k,-s.C.min_in)],low=0)
    if site_limit is not None:
        if type(site_limit)!=int or not 1<=site_limit<=10:
            raise ValueError('site limit')
        add(((k,1) for k in flags.values()),high=site_limit)
    a,b,d=zip(*mat)
    matrix=coo_matrix((d,(a,b)),shape=(len(lower),size)).tocsc()
    r=milp(c,integrality=integral,bounds=Bounds(lb,ub),constraints=LinearConstraint(matrix,lower,upper),
           options={'mip_rel_gap':0.})
    if r.status==2:
        return None
    if not r.success or abs(r.mip_dual_bound-r.fun)>1e-5:
        raise ArithmeticError('uncertain optimum')
    counts=np.rint(r.x[:n]).astype(int)
    obs=[x for j,x in enumerate(seq) if counts[j]]
    missing=[x for j,x in enumerate(floors,m) for _ in range(counts[j])]
    qty=obs+missing
    goal_low=sum(x.wear-x.uncertainty for x in obs)+sum(x.high for x in missing)
    goal_high=sum(x.wear+x.uncertainty for x in obs)+sum(x.low for x in missing)
    if (Counter(x.group for x in qty)!=MIX or obs[:len(fixed)]!=list(fixed)
        or list(s.conflicts(obs)) or not minimum_floors<=len(missing)<=max_floors or any(counts>ub[:n])
        or goal_low<10*lo-1e-8 or goal_high>=10*hi):
        raise ArithmeticError(('assembly',goal_low,goal_high,len(missing)))
    active=Counter(x.source for x in qty)
    if site_limit is not None and len(active)>site_limit:
        raise ArithmeticError('limit')
    paid=Counter()
    for x in qty:
        p=x.price if isinstance(x,Floor) else x.face_usd
        paid[x.source,x.group==t.B]+=p*(1-(cut_pair if x.group==t.B else cut_eight))
    variable=[sum(p*(s.C.buy if site in WALLETS else PRICE) for (site,is_pair),p in paid.items()
                  if is_pair==pair) for pair in (False,True)]
    activation=len(set(active)-WALLETS)*per_site
    for site in WALLETS & set(active):
        wallet=paid[site,True]+paid[site,False]
        activation+=s.C.site+s.C.residual*max(0,s.C.min_in-s.C.spend*wallet)
    cost=sum(variable)+activation
    if abs(cost-r.fun)>1e-6:
        raise ArithmeticError('invoice')
    return dict(total=cost,eight=variable[0],two=variable[1],fixed=activation,
                net=[None if p is None else p-cost for p in income],sources=dict(active),missing=len(missing),
                observed=dict(Counter(x.title for x in obs)),
                indicative=dict(Counter(x.source+' / '+x.title for x in missing)),
                room_upper=10*hi-goal_high),obs,missing


def terms(book):
    """Do not drop otherwise complete third orders when rank four is absent."""
    required=v.f.pulse.P['outputs']
    if any(len(book.get(k,[]))<3 for k in required):
        raise ValueError('incomplete third')
    if any(not all(type(p) in (int,float) and 0<p<1e6 for p in book[k]) or
           sorted(book[k],reverse=True)!=book[k] for k in required):
        raise ValueError('invalid bids')
    if Counter(g for g,*_ in required.values())!={g:2 for g in MIX}:
        raise ValueError('output coverage')
    weights={name:MIX[entry[0]]/20 for name,entry in required.items()}
    prices=v.order_depth({k:book[k] for k in required})
    inc=[v.score(weights,prices,0,j) for j in (2,3,4)]
    if min(prices[k][2][0] for k in weights)<12 or max(
            prices[k][2][0]*w for k,w in weights.items())>.45*inc[1]:
        raise ValueError('exit floor or concentration')
    return (*v.f.pulse.e.target.limits(v.f.pulse.P),inc)


def fallback(rows,book,*,cut_pair=0.,cut_eight=0.,extra=0.,day=t.LATE):
    """Withdraw one physical candidate at a time, retaining its mirrors in
    neither the original nor any other venue. All other prices unchanged.
    Two modes: discounts follow just the chosen two vs every replacement.
    """
    run=price(rows,[],book,cut_pair=cut_pair,cut_eight=cut_eight,observation_day=day)
    if run is None:
        return None
    original,chosen,_=run
    pair=[x for x in chosen if x.group==t.B]
    def after(removed,portable=False):
        pool=[]
        for x in rows:
            if any(x.overlaps(y) for y in removed):
                continue
            if (not portable and x.group==t.B and x not in pair):
                pool.append(x)
            else:
                factor=1-(cut_pair if x.group==t.B else cut_eight)
                pool.append(t.replace(x,face_usd=x.face_usd*factor,face=x.face*factor))
        y=price(pool,[],book,observation_day=day)
        if not y:
            return None
        bill=y[0]
        a,b,c=(x-extra if x is not None else None for x in bill['net'])
        return dict(premium=bill['total']-original['total'],third=b,fourth=c,
                    pass3=a>=1 and b>1e-7,pass4=None if c is None else a>=1 and b>1e-7 and c>=0)
    lines=[]
    for x in chosen:
        ans=after([x])
        line=dict(title=x.title,venue=x.source,face=x.face_usd,after=ans)
        if x.group==t.B and cut_pair:
            line['portable']=after([x],True)
        lines.append(line)
    return dict(one_lost=lines,fail3=sum(not q['after'] or not q['after']['pass3'] for q in lines),
                no_original_eight=after([x for x in chosen if x.group!=t.B]),
                disjoint=after(chosen,True))


def measured(rows,day):
    pulse=v.f.pulse
    items=[]
    for x in pulse.prices(rows):
        group,a,b=pulse.P['inputs'][x.skin]
        q=x.price/1000
        items.append(i.Incoming(x.skin,group,x.site,q,(x.raw-a)/(b-a),0.,
                                x.raw,0.,False,x.site,day,q))
    return items


def pulse_report(data):
    """Use only one validated 3.15.2-style file. Never consult research prices."""
    from datetime import datetime
    pulse=v.f.pulse
    checked=pulse.verify(data)
    day=datetime.fromisoformat(data['started']).date()
    extra=data['extra']
    book=data['book']
    if checked['screen']:
        # Never promote one observation, even when the numerical margin looks good.
        report={'state':'prefilter','confirmed':False,'reason':data['reason']}
        absent=sum(len(b)<3 for b in book.values())
        report['incomplete_outputs']=absent
        if not absent:
            try:
                terms(book)
            except ValueError as err:
                if str(err)!='exit floor or concentration':
                    raise
                report['diagnostic']='risk_limit'
                return report
            x=price(measured(data['first'],day),[],book,observation_day=day)
            if x is None:
                report['diagnostic']='no_basket'
            else:
                report['unverified_only']=dict(paid=x[0]['total']+extra,
                    net=[p-extra if p is not None else None for p in x[0]['net']])
        return report
    items=measured(data['rows'],day)
    if any(len(b)<3 for b in book.values()):
        return {'state':'missing_third','confirmed':False}
    try:
        terms(book)
    except ValueError as err:
        if str(err)=='exit floor or concentration':
            return {'state':'risk_limit','confirmed':False}
        raise
    data0=price(items,[],book,observation_day=day)
    if data0 is None:
        return {'state':'no_basket','confirmed':False}
    bill,chosen,_=data0
    wallet=Counter()
    for x in chosen:
        wallet[x.source]+=x.face_usd
    check=pulse.e.expense(wallet,extra)-.99
    if abs(check-bill['total']-extra)>1e-6:
        raise ArithmeticError('wallet mismatch')
    def score(sheet):
        try:
            _,_,inc=terms(sheet)
        except ValueError:
            return {'eligible':False}
        a,b,c=(x-check if x is not None else None for x in inc)
        return dict(eligible=True,net=[a,b,c],pass3=a>=1 and b>1e-7,
                    pass4=None if c is None else a>=1 and b>1e-7 and c>=0)
    order_result=score(book)
    replacement=fallback(items,book,day=day,extra=extra) if order_result['pass3'] else None
    return dict(state='double',confirmed=True,paid=check,extra=extra,basket=bill['observed'],
                venues=bill['sources'],eight_variable=bill['eight'],two_variable=bill['two'],
                fixed=bill['fixed'],orders=order_result,known_buyers=score(data['known']),fallback=replacement)


def coverage(entries,measured,fraction):
    """Discount scenario only. Unknown wear must lie in the late sample's
    observed envelope, with lower endpoint at an empirical quantile.
    """
    if not 0<=fraction<=1:
        raise ValueError('fraction')
    out=[]
    for x in entries:
        xs=[y for y in measured if y.title==x.title]
        if not xs:
            continue
        lo=sorted(y.wear-y.uncertainty for y in xs)[int(fraction*(len(xs)-1))]
        out.append(t.replace(x,low=max(lo,x.low),high=min(x.high,max(y.wear+y.uncertainty for y in xs))))
    return out


def parse_new(rows,groups,schema):
    out=[]
    rejected=0
    for r in rows:
        try:
            y=v.intake([r],groups,schema,{'W','LIS','JJ','SkinLab','SIH','buycs2','haloskins',
                                        'SkinSwap','SIH-BR','buycs2-BR'})[0]
        except ValueError as err:
            if str(err)!='ambiguous float':
                raise
            rejected+=1
            continue
        out.append(y)
    return out,rejected


def budgets(result,income):
    """Cash-only limits at the selected wear, no credit for unused wallet balances."""
    if result.get('missing') or WALLETS & set(result['sources']):
        raise ValueError('use a measured cash basket')
    base=result['eight']
    pair=result['two']
    out=[]
    for level in (0,.04,.06):
        out.append(dict(base_cut=level,face_cap=t.thresholds(
            income,base*(1-level)+result['fixed'],PRICE)))
    return dict(eight=base,pair_face=pair/PRICE,limits=out,
                pair20_need=[1-(min(income[0]-1,income[1],x)-.8*pair-result['fixed'])/base
                             if x is not None else None for x in income[1:]])


def xoxo_watch(rows,book,schema,minimums):
    """A conditional price-to-wear limit. Remove the most fragile XOXO,
    hold the same two discounted Breakout candidates, reselect the other
    seven. The replacement is an independent cash piece with NO discount.
    Unknown-wear intervals are a feasibility screen, not an extra asset.
    """
    _,selected,_=price(rows,[],book,cut_pair=.2,cut_eight=.06)
    title='StatTrak™ XM1014 | XOXO (Field-Tested)'
    x=min((x for x in selected if x.title==title),key=lambda x:x.face_usd,default=None)
    if x is None:
        return None
    left=[x1 for x1 in rows if not x1.overlaps(x) and x1.group!=t.B]
    pair=[x1 for x1 in selected if x1.group==t.B]
    low,high=schema[x.name]
    money=sorted({round(o.price,3) for o in minimums if o.title==title})
    if not money:
        return None
    market_low=money[0]
    out=dict(reference_face=x.face_usd,quote=market_low)
    observed=[y for y in left if y.title==title]
    out['cheapest_seen']=min((y.face_usd for y in observed),default=None)
    out['lowest_wear_seen']=min((y.raw for y in observed),default=None)
    out['grid']=[]
    for wear in (.15,.18,.20,.21,.22,.23,.24,.25,.27,.30,.33,.36,.379):
        # Nominal cost 0.01. Add it back before computing cash-only
        # willingness to pay. Replacements below current wear may differ.
        w=(wear-low)/(high-low)
        watch=Floor(x.group,x.title,'candidate',.01,1,w,w)
        # Discount the seven measured base rows before adding the new one.
        adjusted=[t.replace(y,face_usd=.94*y.face_usd,face=.94*y.face) for y in left]
        ans=price(adjusted,[watch],book,fixed=pair,cut_pair=.20,minimum_floors=1)
        if not ans:
            out['grid'].append(dict(raw=wear,face_caps=None))
            continue
        bill=ans[0]
        caps=t.thresholds(terms(book)[2],bill['total']-.01*PRICE,PRICE)
        out['grid'].append(dict(raw=wear,face_caps=caps))
    out['lost_base']=[]
    for o in selected:
        if o.group==t.B:
            continue
        # Only the original pair get 20% off. Refit all eight remaining
        # slots at reference prices and convert the resulting cash bill.
        pool=[y for y in rows if y.group!=t.B and not y.overlaps(o)]
        ans=price(pool,[],book,fixed=pair)
        if not ans or WALLETS & set(ans[0]['sources']):
            out['lost_base'].append(dict(title=o.title,face=o.face_usd,need=None))
            continue
        bill=ans[0]
        need=budgets(bill,terms(book)[2])['pair20_need']
        # Verify at the calculated threshold even if a wallet alternative
        # can change the optimum when changing the discount.
        for j,level in enumerate(need,1):
            if level is None or not 0<=level<1:
                continue
            check=price(pool,[],book,fixed=pair,cut_pair=.2,cut_eight=level)[0]
            if abs(min(check['net'][0]-1,*check['net'][1:j+1]))>1e-6:
                need[j-1]=None
        out['lost_base'].append(dict(title=o.title,face=o.face_usd,need=need))
    return out


def research(schema,book,baseline,added,previous,found,minimums):
    _,_,_,old,_,_=t.load_panels(schema,baseline,added,previous)
    groups={x.name:x.group for x in baseline}
    more,rejected=parse_new(found,groups,schema)
    market=markets(minimums,groups,schema)
    # Keep original rows and mutually conflicting alternatives in the solver.
    # Count new overlap components only for the inventory diagnostic.
    new,counts=i.unique_to(more,old)
    all_rows=old+more
    unique,_=i.unique_to(all_rows,[])
    dollars=old+[x for x in more if not x.source.endswith('-BR')]
    obs=coverage(market,unique,0.)
    tenth=coverage(market,unique,.1)
    dom=[x for x in market if x.source in DOMESTIC]
    first,base,_=price(old,[],book)
    anchors=[x for x in base if x.group==t.B]
    lo,hi,income=terms(book)
    def select(rows=all_rows,quotes=(),**kw):
        run=price(rows,quotes,book,**kw)
        return run[0] if run else None
    measurement={'reference':first,'dollar_panel':select(dollars),
                 'independent':select(old+new),'expanded':select(),
                 'fee_stress':select([t.replace(x,source=ALIASES.get(x.source,x.source)) for x in all_rows],per_site=.35),
                 'keep_original_pair':select([x for x in all_rows if x.group!=t.B],fixed=anchors)}
    weights={n:MIX[g]/20 for n,(g,*_) in v.f.pulse.P['outputs'].items()}
    first_income=v.score(weights,v.order_depth(book),0,1)
    out=dict(first_income=first_income,reference_date=t.EARLY.isoformat(),ask_date=t.LATE.isoformat(),
             counts=dict(raw=len(found),rejected=rejected,prior=len(old),
                         more=dict(Counter(x.source for x in more)),distinct=counts,
                         minimums=len(market),markets=len({q.source for q in market}),
                         grades=len({x.title for x in market})),
             normalized=[lo,hi],expected=income,observations=measurement)
    out['budgets']={k:budgets(measurement[k],income) for k in ('reference','expanded')}
    out['two_discount']={}
    for scope,rows in [('expanded',all_rows),('usd',dollars)]:
        out['two_discount'][scope]={str(level):select(rows,cut_eight=level/100,cut_pair=.2)
                                   for level in (0,4,6)}
    out['fallback20_6']=fallback(all_rows,book,cut_pair=.20,cut_eight=.06)
    out['watch']=xoxo_watch(all_rows,book,schema,market)
    out['screens']={}
    for key,floors in [('free',market),('sample',obs),('p10',tenth),('domestic',dom)]:
        q={'all':select(quotes=floors),'base_only':select(quotes=floors,only_base=True)}
        q['base_with_pair20']={}
        for j in ((2,3,4,5,6,7,8) if key!='domestic' else (8,)):
            q['base_with_pair20'][j]=select(quotes=floors,max_floors=j,only_base=True,cut_pair=.2)
        if key in ('free','sample'):
            q['repeat_low']=select(quotes=floors,per_quote=3)
        out['screens'][key]=q
    # Screen independent sources, excluding all price feeds with a
    # possible source match to any observed offer, even on another skin.
    existing={ALIASES.get(x.source,x.source) for x in all_rows}|{'waxpeer.com'}
    independent=[x for x in obs if x.source not in existing]
    out['targets']={}
    for limit in (3,4,5,6):
        q,base_rows,potential=price(all_rows,independent,book,only_base=True,
                                  max_floors=limit,cut_pair=.2)
        limits=[]
        for x in potential:
            name=x.title.rsplit(' (',1)[0]
            l,h=schema[name]
            limits.append(dict(title=x.title,venue=x.source,face=x.price,
                               raw_from=l+x.low*(h-l),
                               raw_to=min(h,l+(x.low+q['room_upper'])*(h-l))))
        out['targets'][limit]=dict(q,individual_caps=limits)
    out['stress']={}
    # Charges on every distinct public purchase source. No cross-mixing
    # unknown floors with sites already represented under a different alias.
    for label,scope in [('direct',[]),('separate',independent)]:
        usable=[t.replace(x,source=ALIASES.get(x.source,x.source)) for x in all_rows]
        out['stress'][label]=select(usable,scope,cut_pair=.20,only_base=True,per_site=.35)
    out['stress']['domestic_sample']=select(quotes=[x for x in obs if x.source in DOMESTIC],
                                            only_base=True,cut_pair=.2)
    return out


if __name__=='__main__':
    def read(path):
        return json.loads(Path(path).read_text(encoding='utf-8-sig'))
    if len(sys.argv)==2:
        result=pulse_report(read(sys.argv[1]))
    else:
        minimums=read(sys.argv.pop())
        found=read(sys.argv.pop())
        previous=read(sys.argv.pop())
        _,schema,book,baseline,added,_,_,_=i.inputs()
        result=research(schema,book,baseline,added,previous,found,minimums)
    print(json.dumps(result,ensure_ascii=False,indent=1,allow_nan=False))
