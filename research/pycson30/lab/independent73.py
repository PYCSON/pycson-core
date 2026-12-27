"""Order-depth study. Cash asks, sale prints, and no-wear price floors
have separate entry points. Nothing here connects to a trading platform.
"""
from collections import Counter, defaultdict
from dataclasses import replace
from itertools import combinations_with_replacement
from pathlib import Path
import json
import math
import sys
import cross3322 as c
import gate315 as gate

s, i, v, t = c.s, c.i, c.v, c.t
C, H, P, S = 'CS20', 'Chroma 2', 'Prisma', 'Spectrum'
INDEPENDENT = {C, H, P, S}
AUG = gate.title('AUG | Death by Puppy', 2)
DJINN = gate.title('FAMAS | Djinn', 4)
INC = gate.title('XM1014 | Incinegator', 4)
R8 = gate.title('R8 Revolver | Skull Crusher', 4)
THREE = {C:7, H:3}
TWO = {C:7, H:2, P:1}
REJECT = {C:7, H:1, P:2}
CHECKS = {'7C3H':THREE,'7C2H1P':TWO,'7C1H2P':REJECT}
FIXED = s.C.fixed


def cash_book(book):
    # The lab optimizer constrains concentration before its fixed charge.
    # Move that charge into each outcome first, undo the constant in its
    # returned objective, and verify every result independently below.
    new={}
    for n,seq in book.items():
        if (not isinstance(seq,list) or any(type(x) not in (float,int) or
                not 0<x<1e6 for x in seq) or seq!=sorted(seq,reverse=True)):
            raise ValueError('depth')
        new[n]=[x-FIXED/s.C.sell for x in seq]
    return new


def economics(mix,book,active=None):
    if sum(mix.values())!=10 or any(type(x)!=int or x<=0 for x in mix.values()):
        raise ValueError('counts')
    if active is None:
        active=s.groups(book)
    if not set(mix)<=set(active) or any(len(active[g][2])!=2 for g in mix):
        return None
    low=max(active[g][0] for g in mix)
    high=min(active[g][1] for g in mix)
    if not low<high:
        return None
    w={k:q/20 for g,q in mix.items() for k in active[g][2]}
    ladder=v.order_depth(book)
    cash=[v.score(w,ladder,0,j) for j in (1,2,3,4)]
    if cash[2] is None or cash[2]<=0:
        return None
    shares={k:ladder[k][2][0]*weight/cash[2] for k,weight in w.items()}
    floor=min(ladder[k][2][0] for k in w)
    peak=max(shares.values())
    return dict(eligible=floor>=12 and peak<=.45,peak=peak,driver=max(shares,key=shares.get),
                low=low,high=high,income=cash,floor=floor)


def find(rows,book,slots=0,cut=.2,base=0.,rank=3,force=None):
    """Only cash sources, same panel. A marked discount never compounds with base."""
    if (not 0<=base<=cut<1 or type(slots)!=int or slots not in (0,1,2) or
            rank not in (3,4) or any(x.marked or x.day!=t.LATE or x.venue!='proxy'
            or not math.isclose(x.face,1.02*x.face_usd,abs_tol=1e-9) for x in rows)):
        raise ValueError('dated cash panel only')
    adjusted=cash_book(book)
    active=s.groups(book)
    if not {x.group for x in rows}<=set(active) or any(
            len(book[n])<rank or book[n][2]*s.C.sell-FIXED<12
            for g in {x.group for x in rows} for n in active[g][2]):
        raise ValueError('missing or weak reference')
    pool=[replace(x,face=x.face*(1-base)) for x in rows]
    d=1-(1-cut)/(1-base) if slots else 0.
    if slots and d<=0:
        raise ValueError('special rate must exceed ordinary rate')
    result=s.solve(pool,adjusted,guard=True,rank=rank,forced=force,discount=(slots,d))
    if result is None:
        return None
    z,items=result
    e=economics(z['mix'],book)
    ordinary=sum(x.face_usd for x in items if not x.marked)
    spotted=sum(x.face_usd for x in items if x.marked)
    bill=(ordinary*(1-base)+spotted*(1-cut))*c.PRICE
    net=[a-bill if a is not None else None for a in e['income']]
    if not e['eligible'] or not math.isclose(z['cost']-FIXED,bill,abs_tol=1e-7) or any(
            a is not None and abs(a-b-FIXED)>1e-6 for a,b in zip(net,z['net'])):
        raise ArithmeticError('fee, concentration or rank')
    caps=t.thresholds(e['income'][1:],ordinary*(1-base)*c.PRICE,c.PRICE)
    return dict(mix=z['mix'],inputs=z['materials'],special=z.get('simulated_slots',{}),
                bill=bill,net=net,ordinary_face=ordinary,special_face=spotted,
                max_special_face=caps if slots else None,loss3=z['loss'],peak=e['peak'],
                normalized=z['normalized'],wear_margin=z['room'],
                third=net[1]>=1 and net[2]>1.e-7,fourth=net[1]>=1 and net[2]>1.e-7 and net[3]>=0),items


def one_per_price(rows):
    # One cash-equivalent quote per site, title and grade. Indicative only.
    unique=set()
    prices=defaultdict(list)
    for g,title,source,value in rows:
        if (title,source) in unique or not 0<value<1e5:
            raise ValueError('bad indicative price')
        unique.add((title,source))
        prices[g].append(value)
    return {g:sorted(values) for g,values in prices.items()}


def relaxed(prices,book):
    """Optimistic price-only envelope. With a common discount on any two
    items, the bill is monotone in each raw price. Take cheapest q first
    in each collection and assign the discount to the two largest prices.
    """
    if set(prices)!=INDEPENDENT or any(not a or a!=sorted(a) for a in prices.values()):
        raise ValueError('coverage')
    active=s.groups(book)
    totals=Counter()
    opt={}
    for names in combinations_with_replacement(sorted(prices),10):
        mix=dict(Counter(names))
        totals['compositions']+=1
        e=economics(mix,book,active)
        if not e or not e['eligible'] or e['income'][3] is None:
            continue
        totals['depth_wear_and_risk']+=1
        cap=e['income']
        for mode in ('repeat','one'):
            costs=sorted(x for g,q in mix.items() for x in
                         ([prices[g][0]]*q if mode=='repeat' else prices[g][:q]))
            if len(costs)!=10:
                continue
            for k in (0,1,2):
                bill=(sum(costs)-.2*sum(costs[10-k:]))*c.PRICE
                for j in (3,4):
                    margin=min(cap[1]-1,cap[j-1])-bill
                    key=f'{mode}_{k}_q{j}'
                    if key not in opt or opt[key]['margin']<margin:
                        opt[key]=dict(mix=mix,bill=bill,margin=margin,net=cap[j-1]-bill)
    delta={g:sum(book[n][2] for n in active[g][2])*s.C.sell/20-c.PRICE*ps[0]
           for g,ps in prices.items()}
    return dict(counts=dict(totals),best=opt,unit_before_shared_charge=delta)


def cuts_only(rows,book,n,rank):
    """Minimum common reduction for exactly n deals, all other offers at face.
    The optimized margin is the maximum of finitely many affine functions.
    Moving to the active line's root and solving again gives a global
    break-even certificate when the newly optimized margin is zero.
    """
    if n not in (1,2) or rank not in (3,4):
        raise ValueError('slots / rank')
    rate=.2
    for _ in range(24):
        result=find(rows,book,n,cut=rate,rank=rank)
        if not result:
            return dict(state='no_basket')
        z,chosen=result
        margin=min(z['net'][1]-1,z['net'][rank-1])
        if abs(margin)<=1e-6:
            return dict(state='boundary',rate=rate,margin=margin,mix=z['mix'],
                        ordinary=z['ordinary_face'],special=z['special'],
                        special_before=z['special_face'],cap=z['max_special_face'],
                        avg_window=[economics(z['mix'],book)[key] for key in ('low','high')])
        rate-=margin/(z['special_face']*c.PRICE)
        if rate<=0:
            return dict(state='no_discount_needed')
        if rate>=1.:
            rate=1.-1e-8
            best=find(rows,book,n,cut=rate,rank=rank)[0]
            if min(best['net'][1]-1,best['net'][rank-1]) < -1e-6:
                return dict(state='cannot_cover')
    raise ArithmeticError('no certified boundary')


def sold_replay(rows,sales,book):
    # Hindsight purchases are kept out of the live and uniform-cut experiments.
    pool=[replace(x,venue='proxy',face=x.face_usd*1.028*i.r.carry((t.LATE-x.day).days)/s.HOLD)
          for x in sales]
    z,items=s.solve(rows+pool,cash_book(book),guard=True,prior_limit=2)
    paid=z['cost']-FIXED
    e=economics(z['mix'],book)
    if not e['eligible']:
        raise ArithmeticError('screen')
    return dict(mix=z['mix'],bill=paid,third=e['income'][2]-paid,
                fourth=e['income'][3]-paid,sold=dict(Counter(x.title for x in items if x.marked)))


def resilience(rows,book):
    # Discounts stay attached to the chosen two. Hold both and refit all
    # other positions. Losing a deal specifically requires full-price refill.
    base=.06
    main,used=find(rows,book,2,base=base,force=THREE)
    hits=[x for x in used if x.marked]
    out=[]
    for missing in used:
        pool=[]
        for x in rows:
            if missing.overlaps(x):
                continue
            level=.2 if any(x.overlaps(h) for h in hits) else base
            pool.append(replace(x,face=x.face*(1-level)))
        trial=s.solve(pool,cash_book(book),guard=True,forced=THREE)
        z=None
        if trial:
            y,picked=trial
            z=dict(third=y['net'][2]+FIXED,fourth=y['net'][3]+FIXED,
                   retained_deals=sum(any(x.overlaps(h) for h in hits) for x in picked))
        # The prior eight are budgeted; a new replacement pays the full ask.
        strict=[replace(x,face=x.face/(1-base)) if not any(
            x.overlaps(u) for u in used) else x for x in pool]
        other=s.solve(strict,cash_book(book),guard=True,forced=THREE)
        if other:
            z.update(full_third=other[0]['net'][2]+FIXED,full_fourth=other[0]['net'][3]+FIXED)
        out.append(dict(title=missing.title,deal=missing.marked,replacement=z))
    return dict(base=main,missing=out)


def absorption(rows,book,minima):
    """Seven FT AUGs, one ordinary BS Djinn, two discounted BS Djinn.
    The cheapest missing prices have no observed wear, so these are
    cost barriers, not evidence of purchasable supply.
    """
    a=sorted(x.face_usd for x in rows if x.title==AUG)
    d=sorted(x.face_usd for x in rows if x.title==DJINN)
    if len(a)<7 or len(d)<3:
        raise ValueError('too few priced pieces')
    ach=min(p for n,g,site,p,num in minima if n=='AUG | Death by Puppy' and g=='FT')
    dch=min(p for n,g,site,p,num in minima if n=='FAMAS | Djinn' and g=='BS')
    e=economics(THREE,book)
    incomes=e['income'][1:]
    raw=sum(a[:7])+d[2]
    deal=.8*sum(d[:2])
    def scenario(ordinary):
        return dict(basis_face=ordinary,maximum_pair_face=t.thresholds(incomes,ordinary*c.PRICE,c.PRICE),
                    conditional_net=[p-(ordinary+deal)*c.PRICE for p in incomes])
    table={}
    for k in range(8):
        table[k]=scenario(sum(a[:7-k])+k*ach+d[2])
    max_aug=[(min(incomes[0]-1,x)/c.PRICE-d[2]-deal)/7 for x in incomes[1:]]
    return dict(aug_face=ach,djinn_face=dch,deal_face=deal,kept_djinn=d[2],
                max_aug=max_aug,by_replaced_aug=table,optimistic_eight=scenario(7*ach+dch),
                max_base_cut=1-(7*ach+dch)/raw,minimum_pair_cost=2*dch,
                uncut_net=[p-(raw+sum(d[:2]))*c.PRICE for p in incomes])


def stress73(rows,book):
    z,picks=find(rows,book,2,base=.06,force=THREE)
    income=economics(THREE,book)['income']
    # All prices are fixed at the chosen wear. Apply the extra reserve once.
    result={}
    for b in (0,.04,.06):
        eight=z['ordinary_face']*(1-b)
        pair=z['special_face']*.8
        cost=(eight+pair)*c.PRICE
        result[str(b)]=dict(max_pair_face=t.thresholds(income[1:],eight*c.PRICE,c.PRICE),
                            net=[x-cost for x in income],extra35=[x-cost-.35 for x in income],
                            exit_down1=[.99*(x+FIXED)-FIXED-cost for x in income],
                            bill=cost)
    return dict(steps=result,minimum_base_cut=[1-(min(income[1]-1,y)/c.PRICE-.8*z['special_face'])/
                 z['ordinary_face'] for y in income[2:]],
                 selected_sites=dict(Counter(x.source for x in picks)))


def replay_gate(data):
    """Existing complete 3.15.3 observations only. No external inputs.
    The 3.15.2 pulse file does not cover these inputs or exits.
    """
    items=gate.validate(data)
    out={}
    for label,mix in CHECKS.items():
        p=dict(allocation=mix,inputs={n:r for n,r in gate.INPUTS.items() if r[0] in mix},
               outputs={n:r for n,r in s.rv.OUTPUTS.items() if r[0] in mix})
        if not set(p['outputs'])<=set(gate.OUT):
            raise ValueError('outside gate')
        try:
            combo=gate.cheapest(p,items)
        except gate.e.Budget:
            out[label]={'state':'budget'}
            continue
        bill=combo['bill'] if combo else None
        result={k:gate.marks(p,data[k],bill,data['extra']) for k in ['book','known']}
        out[label]=dict(result,state='matched' if combo else 'unfilled',bill=bill)
    return out


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def scope(root):
    from zipfile import ZipFile
    with ZipFile(Path(root)/'PYCSON_313_replay.zip') as src:
        records=json.loads(src.read('PYCSON_313_replay/app/schema.json'))
    schema,groups={},{}
    for level,name,ins,outs in records:
        g=name[4:-11]
        if level!='Cla' or g not in s.EX:
            continue
        for skin,a,b in ins:
            key='StatTrak™ '+skin
            groups[key]=g
            schema[key]=(a/100,b/100)
    if set(groups.values())!=INDEPENDENT|t.GROUPS:
        raise ValueError('schema')
    return schema,groups


def study(root,depth,physical,minima,sales,previous,extra):
    schema,groups=scope(root)
    book=s.rv.validate(depth,True)
    rows=v.intake(physical,groups,schema,{'LIS','Land'})
    if any(x.group not in INDEPENDENT for x in rows):
        raise ValueError('independent scope')
    panel,counts=i.unique_to(rows,[])
    historic=[i.parse(r,groups,schema,t.LATE,True) for r in sales]
    past,overlap=i.unique_to(historic,panel)
    q=one_per_price([(groups['StatTrak™ '+n],n+' ('+grade+')',site,p) for n,grade,site,p,count
                     in minima if type(count)==int and count>0])
    links=[r for k in ['late','extra'] for r in previous[k] if groups.get(r[0].rsplit(' (',1)[0]) in t.GROUPS]
    comp=v.intake(links,groups,schema,{'LIS','Land','Bandit'})
    additions,_=c.parse_new(extra,groups,schema)
    orig,cover=i.unique_to(comp+[x for x in additions if x.source!='W' and not x.source.endswith('-BR')],[])
    out=dict(asks=counts,old=cover,sales=overlap,domains=len({r[2] for r in minima}),
             minima=len(minima),price_bound=relaxed(q,book),
             exit_terms={k:economics(m,book) for k,m in CHECKS.items()},
             hindsight=sold_replay(panel,past,book),rates={})
    for label,pool in [('independent',panel),('combined',panel+orig)]:
        series=out['rates'][label]={}
        for n in range(3):
            for b in ([0,4,6] if n else [0]):
                for rank in (3,4):
                    trial=find(pool,book,n,base=b/100,rank=rank)
                    series[f'{n}_{b}_q{rank}']=trial[0] if trial else None
    out['only_deals']={f'{n}_q{rank}':cuts_only(panel+orig,book,n,rank)
                       for n in (1,2) for rank in (3,4)}
    out['cash_replacement']=resilience(panel,book)
    out['aug_depth']=absorption(panel,book,minima)
    out['stress73']=stress73(panel,book)
    return out


if __name__=='__main__':
    if len(sys.argv)==2:
        result=replay_gate(read(sys.argv[1]))
    else:
        result=study(sys.argv[1],*(read(p) for p in sys.argv[2:]))
    print(json.dumps(result,ensure_ascii=False,indent=1,allow_nan=False))
