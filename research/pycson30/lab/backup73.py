"""7+3 exit substitution and small-set search. Offline, USD. Hypothetical
external bids cannot turn a negative native book into a verified result.
"""
from itertools import combinations
import json
import math
import sys

import independent73 as lab
from pulse_audit315 import rounded

s,v,t=lab.s,lab.v,lab.t
W='Waxpeer'
A=lab.gate.WILDFIRE
F=lab.gate.MEDAL
M=lab.gate.title('M4A1-S | Hyper Beast',4)
N=lab.gate.title('MAC-10 | Neon Rider',2)
NAMES=(A,F,M,N)
SHORT=dict(zip(NAMES,('Wildfire','Commemoration','Hyper Beast','Neon Rider')))
FEEDS=('folder','price','analyst')
TOL=1e-7


def weights(j):
    if type(j)!=int or not 1<=j<=9:
        raise ValueError('two collections')
    return {n:(j if n in (A,F) else 10-j)/20 for n in NAMES}


def relay(data,omit=()):
    """At most one observation per output per venue, lowest conflicting bid.
    Public Waxpeer summaries never count beside private Waxpeer orders.
    """
    if set(data)!=set(NAMES) or not set(omit)<=set(FEEDS):
        raise ValueError('exact title/relay coverage required')
    quotes={n:{} for n in NAMES}
    for n,d in data.items():
        if set(d)!=set(FEEDS):
            raise ValueError('missing relay')
        for src,rows in d.items():
            if src in omit:
                continue
            for site,p,q in rows:
                if site=='Steam Market' or site==W:
                    continue
                if q is not None and (type(q)!=int or q<0):
                    raise ValueError('invalid quantity')
                if q==0:
                    continue
                amount=v.net(site,p)
                quotes[n][site]=min(amount,quotes[n].get(site,amount))
    return quotes


def combine(book,offers,*,sites=None,only=None,mode='pooled'):
    """Three incompatible questions. Rank within the original book, across
    separate public venues or after mixing in at most one bid per extra site.
    """
    if mode not in ('native','pooled','external') or set(offers)!=set(NAMES):
        raise ValueError('rank definition')
    seq={}
    for n in NAMES:
        line=book[n]
        if (any(type(x) not in (int,float) or not 0<x<1e5 for x in line)
                or list(line)!=sorted(line,reverse=True)):
            raise ValueError('unsorted native orders')
        a=[] if mode=='external' else [(v.net(W,p),W) for p in line]
        if mode!='native':
            for site,p in offers[n].items():
                if site==W or site not in set(v.RATES)|{'YouPin898'} or not 0<=p<1e6:
                    raise ValueError('invalid external receipt')
                if (sites is None or site in sites) and (only is None or (n,site) in only):
                    a.append((p,site))
        seq[n]=sorted(a,reverse=True)
    return seq


def evaluate(ladder,bill,j=7,loss=0.,extra=0.):
    if not (0<bill<1e6 and 0<=loss<1 and 0<=extra<1e6):
        raise ValueError('cost or shock')
    w=weights(j)
    # Loss applies to proceeds after the modeled exit fees.
    q=[v.score(w,ladder,0,k) for k in (2,3,4)]
    receipts=[None if x is None else x*(1-loss) for x in q]
    net=[None if x is None else x-bill-extra for x in receipts]
    peak=prob=floor=worst=None
    if q[1] is not None and q[1]>0:
        r={n:ladder[n][2][0]*(1-loss) for n in w}
        peak=max(w[n]*r[n] for n in w)/receipts[1]
        floor=min(r.values())
        prob=sum(w[n] for n in w if r[n]<bill+extra)
        worst=floor-bill-extra
    eligible=(peak is not None and peak<=.45 and floor>=12)
    pass3=eligible and net[0]>=1 and net[1]>TOL
    pass4=pass3 and net[2] is not None and net[2]>=0
    return dict(net=net,peak=peak,floor=floor,loss3=prob,worst3=worst,
                meets3=pass3,meets4=pass4,
                missing4=[SHORT[n] for n in w if len(ladder[n])<4])


def two_contracts(ladder,first,second,rank,loss=0.,extra=0.):
    """Same frozen book, independent output draws. One unit per quote.
    Consecutive equal outcomes use rank and rank+1. No replenishment.
    """
    if rank not in (3,4):
        raise ValueError('target rank')
    a=evaluate(ladder,first,loss=loss,extra=extra)
    b=evaluate(ladder,second,loss=loss,extra=extra)
    w=weights(7)
    missing=[SHORT[k] for k in w if len(ladder[k])<rank+1]
    if missing:
        return dict(state='insufficient depth',missing_next=missing)
    values={k:[x[0]*(1-loss) for x in ladder[k][rank-1:rank+1]] for k in w}
    collision=sum(t*t for t in w.values())
    drop={SHORT[k]:w[k]**2*(x-y) for k,(x,y) in values.items()}
    second_after=b['net'][rank-2]-sum(drop.values())
    cases=[(w[i]*w[j],values[i][0]+values[j][int(i==j)]-first-second-2*extra)
           for i in w for j in w]
    total=sum(p*z for p,z in cases)
    if abs(total-a['net'][rank-2]-second_after)>1.e-6:
        raise ArithmeticError('order consumption')
    return dict(state='fixed book, independent draws',same_outcome=collision,
                drop=sum(drop.values()),by_outcome=drop,second_after=second_after,
                total=total,loss_both_combined=sum(p for p,z in cases if z<0),
                low=min(z for p,z in cases),high=max(z for p,z in cases))


def consume(ladder,outcome):
    """Apply the same depth shock after one exit. Drop a single best unit
    in that title, so the next third and fourth are the former fourth/fifth.
    """
    if outcome not in NAMES or not ladder[outcome]:
        raise ValueError('missing first exit')
    return {n:seq[int(n==outcome):] for n,seq in ladder.items()}


def replan(ladder,bills,loss=.01,extra=.35):
    """Compare previously feasible collection counts on unused materials.
    Repricing does not change the minimum procurement bill for a given mix.
    Never pre-buy the second batch in this conditional screen.
    """
    branches={}
    for n in NAMES:
        rest=consume(ladder,n)
        alternatives=[]
        for j,bill in bills.items():
            z=evaluate(rest,bill,j,loss,extra)
            if z['meets3'] and z['net'][2] is not None:
                u,v3,v4=z['net']
                alternatives.append((min(u-1.,v3,v4),j,z))
        if not alternatives:
            branches[SHORT[n]]=dict(state='no eligible second order-depth test')
            continue
        _,j,z=max(alternatives)
        branches[SHORT[n]]=dict(state='candidate' if z['meets4'] else 'hold',
                               cs20=j,net=z['net'],peak=z['peak'])
    return branches


def additional_awp(ladder,bill,loss=.01,extra=.35):
    """Minimum new net bid (cents) to clear all four 7+3 continuations.
    Start at the necessary fourth-receipt bound, then check all conditions.
    Above the best existing quote, none of ranks two to four change.
    """
    w=weights(7)
    branches=[consume(ladder,n) for n in NAMES]
    if any(len(seq)<4 for a in branches for seq in a.values()):
        return dict(state='missing next bid')
    lower=0.
    for a in branches:
        other=sum(w[k]*a[k][3][0] for k in w if k!=A)
        req=((bill+extra)/(1-loss)-other)/w[A]
        if req>a[A][3][0]:
            lower=max(lower,req)
    def values(q):
        return [evaluate({**a,A:sorted(a[A]+[(q,'additional')],reverse=True)},
                         bill,loss=loss,extra=extra) for a in branches]
    if all(z['meets4'] for z in values(0.)):
        return dict(state='no additional bid required')
    limit=math.ceil(ladder[A][0][0]*100)
    if limit>100000:
        raise ValueError('outside scoped search budget')
    for k in range(max(1,math.floor(lower*100)),limit+1):
        if all(z['meets4'] for z in values(k/100)):
            if all(z['meets4'] for z in values((k-1)/100)):
                raise ArithmeticError('nonminimal extra quote')
            return dict(state='conditional',minimum_net=k/100)
    return dict(state='insufficient')


def threshold(book,bill,extra=0.,loss=0.):
    """One outside Wildfire bid only. The second and third native bids cap
    the improvement. A very high bid may affect the concentration test.
    """
    if not (0<bill<1e6 and 0<=extra<1e6 and 0<=loss<1):
        raise ValueError('threshold costs')
    w=weights(7)
    if any(len(book[n])<3 for n in w):
        return dict(state='missing native depth')
    blank={n:{} for n in w}
    native=combine(book,blank)
    def with_quote(net):
        seq={n:list(a) for n,a in native.items()}
        seq[A]=sorted(seq[A]+[(net,'single')],reverse=True)
        return evaluate(seq,bill,extra=extra,loss=loss)
    top=native[A][0][0]
    if with_quote(0)['meets3']:
        return dict(state='already clears without new bid')
    # Baseline has no passing condition. Over all possible bid sizes,
    # Q2, Q3 and the payout floor are monotone. The concentration criterion
    # gives one lower bound per other outcome and an upper bound for AWP.
    if top<=0:
        return dict(state='insufficient')
    other=[sum(w[n]*native[n][r][0] for n in w if n!=A) for r in (1,2)]
    peak=max(w[n]*native[n][2][0] for n in w if n!=A)
    bound2=((bill+extra+1)/(1-loss)-other[0])/w[A]
    bound3=max(((bill+extra+TOL)/(1-loss)-other[1])/w[A],
               12/(1-loss),(peak/.45-other[1])/w[A])
    limits=[req for req,idx in [(bound2,1),(bound3,2)] if native[A][idx][0]<req]
    lower=max([0.]+limits)
    cents=math.ceil(lower*100-1.e-8)
    # Re-check at cent precision including strict ties, order caps and peak.
    for m in (cents,cents+1):
        out=with_quote(m/100)
        if out['meets3']:
            if m>0 and with_quote((m-1)/100)['meets3']:
                raise ArithmeticError('nonminimal limit')
            return dict(state='conditional',minimum_net=m/100,at_minimum=out['net'],
                        at_large_bid=with_quote(top)['net'],
                        large_bid_meets3=with_quote(top)['meets3'])
    return dict(state='insufficient',at_large_bid=with_quote(top)['net'])


def scan(book,offers,bill,j=7,loss=0.,extra=0.):
    """All subsets of one or two alternative sites. One quote per title,
    never expand an indicated quantity into multiple bids.
    """
    V=sorted(set().union(*(set(d) for d in offers.values())))
    def run(sites):
        return evaluate(combine(book,offers,sites=sites),bill,j,loss,extra)
    single={k:run([k]) for k in V}
    pairs=[]
    for a,b in combinations(V,2):
        x=run((a,b))
        ok=single[a]['meets3'] and single[b]['meets3']
        pairs.append(dict(sites=[a,b],net=x['net'],meets3=x['meets3'],meets4=x['meets4'],
                          survives_one_outage3=ok))
    pairs.sort(key=lambda x:(x['meets4'],x['net'][2] if x['net'][2] is not None else -1e9),reverse=True)
    return dict(single={k:x['net'] for k,x in single.items()},pair_count=len(pairs),
                pass4=sum(x['meets4'] for x in pairs),
                robust=sum(x['meets4'] and x['survives_one_outage3'] for x in pairs),
                shortlist=[x for x in pairs if x['meets4']],best=pairs[0] if pairs else None)


def smallest(book,offers,bill,sites,extra=0.,loss=0.):
    """Minimum individual outside observations needed for the specified sites."""
    keys=[(n,k) for n in NAMES for k in sites if k in offers[n]]
    if len(keys)>12 or len(set(keys))!=len(keys):
        raise ValueError('small distinct scope only')
    answer={}
    for m in range(len(keys)+1):
        for ks in combinations(keys,m):
            x=evaluate(combine(book,offers,only=set(ks)),bill,extra=extra,loss=loss)
            for rank in (3,4):
                if x['meets'+str(rank)] and (rank not in answer or
                     (len(answer[rank]['quotes'])==m and answer[rank]['net'][rank-2]<x['net'][rank-2])):
                    answer[rank]=dict(net=x['net'],quotes=[(SHORT[n],k) for n,k in ks])
        if 4 in answer:
            break
    return answer


def intersect(first,second,groups,schema):
    """Require title, venue and exact displayed wear in both observations."""
    def panel(z):
        got={}
        for name,raw,p,venue in z:
            if groups.get(name.rsplit(' (',1)[0]) not in (lab.C,lab.H):
                continue
            if type(p) not in (float,int) or not .001<=p<=1e5:
                raise ValueError('public ask')
            k=(name,raw,venue)
            got[k]=max(got.get(k,0),p)
        return got
    a,b=panel(first),panel(second)
    rows=[[n,w,max(a[n,w,z],b[n,w,z]),z] for n,w,z in sorted(a.keys()&b.keys())]
    observed=v.intake(rows,groups,schema,{'LIS','Land'})
    pool,stat=lab.i.unique_to(observed,[])
    return pool,dict(counts=[len(a),len(b)],intersection=len(rows),
                     raised=sum(a[k]!=b[k] for k in a.keys()&b.keys()),unique=len(pool),
                     sources=stat['channels'])


def basket(pool,book,j=7,buffer=.002):
    if not 0<=buffer<.05:
        raise ValueError('wear reserve')
    mix={lab.C:j,lab.H:10-j}
    weights(j)
    run=t.solve(v.pad(pool,buffer),mix,book)
    if not run:
        return None,[]
    z,picks=run
    if abs(z['cost']-sum(q.face_usd for q in picks)*lab.c.PRICE)>1e-6:
        raise ArithmeticError('purchase bill')
    return dict(bill=z['cost'],mean=z['mean'],room=z['room']+buffer,
                materials=z['materials'],sources=z['sources']),picks


def scenarios(book,offers,bill,extra=0.):
    def look(sites,**opts):
        return evaluate(combine(book,offers,sites=sites),bill,extra=extra,**opts)
    pair=['Market.CSGO','White Market']
    return dict(native=look([]),wildfire=threshold(book,bill,extra),
                wildfire_stress=threshold(book,bill,extra+.35,.01),
                external_only=evaluate(combine(book,offers,mode='external'),bill,extra=extra),
                two_sites=look(pair),crowded=scan(book,offers,bill,extra=extra),
                minimum=smallest(book,offers,bill,pair,extra),
                stress=scan(book,offers,bill,extra=extra+.35,loss=.01),
                stress_minimum=smallest(book,offers,bill,pair,extra+.35,.01))


def dependencies(book,offers,bill,public):
    """A venue can be quoted by several relays. A relay outage cannot
    raise any of the remaining prices when testing individual overlaps."""
    pair=('Market.CSGO','White Market')
    keys={(n,k) for n in NAMES for k in pair if k in offers[n]}
    def measure(rows):
        ladder=combine(book,offers,only=rows)
        return dict(net=evaluate(ladder,bill)['net'],
                    stress=evaluate(ladder,bill,extra=.35,loss=.01)['net'])
    dual={(n,k) for n,k in keys if sum(
              any(site==k and q!=0 for site,p,q in records)
              for records in public[n].values())>=2}
    single={SHORT[n]+' / '+k:measure(keys-{(n,k)}) for n,k in sorted(keys)}
    all3=keys|{(n,'ECOSteam') for n in NAMES if 'ECOSteam' in offers[n]}
    return dict(double_report_only=measure(dual),double_report_count=len(dual),
                no_external_wildfire=measure({x for x in keys if x[0]!=A}),
                one_quote_lost=single,three_sites=measure(all3),
                outages={k:measure({x for x in all3 if x[1]!=k}) for k in pair+('ECOSteam',)})


def run(archive,depth,first,second,public):
    prices=s.rv.validate(depth,True)
    book={k:prices[k] for k in NAMES}
    if any(len(x)<4 for x in book.values()):
        raise ValueError('incomplete native reference')
    offers=relay(public)
    schema,groups=lab.scope(archive)
    panel,meta=intersect(first,second,groups,schema)
    plan,chosen=basket(panel,book)
    if not chosen:
        raise ValueError('missing 7+3 materials')
    bill=plan['bill']
    alt=[x for x in panel if not any(y.overlaps(x) for y in chosen)]
    reserve,more=basket(alt,book)
    if any(x.overlaps(y) for x in chosen for y in more):
        raise ArithmeticError('shared ingredients')
    core=['Market.CSGO','White Market']
    def results(z):
        if not z:
            return None
        cost=z['bill']
        return dict(**z,native=evaluate(combine(book,offers,sites=[]),cost)['net'],
                    pair=evaluate(combine(book,offers,sites=core),cost)['net'],
                    stress=evaluate(combine(book,offers,sites=core),cost,loss=.01,extra=.35)['net'])
    lost=[]
    for x in chosen:
        z,_=basket([item for item in panel if not x.overlaps(item)],book)
        lost.append(z and z['bill'])
    cuts={}
    for src in FEEDS:
        prices=relay(public,[src])
        cuts[src]=dict(pair=evaluate(combine(book,prices,sites=core),bill)['net'],
                       external=evaluate(combine(book,prices,mode='external'),bill)['net'])
    sweep=[]
    for j in range(1,10):
        try:
            t.bounds({lab.C:j,lab.H:10-j},book)
        except ValueError as e:
            if str(e)!='concentration':
                raise
            continue
        z,_=basket(panel,book,j)
        if not z:
            continue
        a=evaluate(combine(book,offers,sites=[]),z['bill'],j)
        b=evaluate(combine(book,offers,sites=core),z['bill'],j)
        sweep.append(dict(cs20=j,bill=z['bill'],native=a['net'],pooled=b['net'],
                          peak=b['peak'],meets4=b['meets4']))
    qty={SHORT[n]:len(offers[n]) for n in NAMES}
    standalone=combine(book,offers,mode='external')
    def dropped(k):
        d={n:{z:p for z,p in a.items() if z!=k} for n,a in offers.items()}
        return evaluate(combine(book,d,mode='external'),bill)['net'][1]
    budget=threshold(book,bill)
    consecutive={}
    conditional={}
    if reserve:
        bills={row['cs20']:z['bill'] for row in sweep
               if (z:=basket(alt,book,row['cs20'])[0])}
        for key,sites in [('native',[]),('pair',core),('trio',core+['ECOSteam'])]:
            ladder=combine(book,offers,sites=sites)
            conditional[key]=dict(branches=replan(ladder,bills),
                                   residual_bids=additional_awp(ladder,reserve['bill']))
            if key=='pair' and 'ECOSteam' in offers[A]:
                with_one={**ladder,A:sorted(ladder[A]+[(offers[A]['ECOSteam'],'ECOSteam')],
                                           reverse=True)}
                conditional['one_more_awp']=replan(with_one,bills)
            for scenario,loss,extra in [('base',0.,0.),('stress',.01,.35)]:
                consecutive[key+'_'+scenario]={
                    j:two_contracts(ladder,bill,reserve['bill'],j,loss,extra)
                    for j in (3,4)}
    gross={}
    if 'minimum_net' in budget:
        for k in ('Market.CSGO','White Market','ECOSteam'):
            gross[k]=math.ceil(100*(budget['minimum_net']+1)/v.RATES[k])/100
    return dict(scope='Scenario only. Non-synchronous. USD per contract. Net arrays: ranks 2/3/4.',
                known_buyers={SHORT[n]:len(depth['known'][n]) for n in NAMES},
                sources=meta,external_count=qty,first=results(plan),second=results(reserve),
                replacement_bills=lost,limits=scenarios(book,offers,bill),
                consecutive=consecutive,conditional=conditional,
                dependencies=dependencies(book,offers,bill,public),
                wildfire_gross_screen=gross,relay_omission=cuts,ratios=sweep,
                external_site_omission={k:dropped(k) for k in sorted({z for seq in
                                      standalone.values() for p,z in seq})})


def gate_replay(data):
    """No references or alternative offers are imported into a native gate."""
    z=lab.replay_gate(data)['7C3H']
    if z['state']!='matched':
        return z
    bill=z['bill']
    return dict(state='native only',bill=bill,native=z['book'],known=z['known'],
                outside_requirement=threshold(data['book'],bill,data['extra']))


if __name__=='__main__':
    if len(sys.argv)==2:
        result=gate_replay(lab.read(sys.argv[1]))
    elif len(sys.argv)==6:
        result=run(sys.argv[1],*[lab.read(f) for f in sys.argv[2:]])
    else:
        raise SystemExit('backup73.py GATE  |  backup73.py ARCHIVE DEPTH OLD NEW RELAYS')
    print(json.dumps(rounded(result),indent=2,ensure_ascii=False,allow_nan=False))
