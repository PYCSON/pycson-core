"""Conditional exclusion on the locked ten. No orders leave memory.

One decision bit per observed, otherwise eligible null-deadline order+terms.
B is the intersection of B1 and B2. C and D keep only still-present accounts.
A successful branch is a sensitivity, never a basis for selecting or executing.
"""
from collections import defaultdict
from fractions import Fraction as F
from itertools import accumulate
from math import lcm
from time import monotonic
import ten
import verify as v

LABELS=('B2','C','D')
LEVELS=('stage','line','stress')


class Limit(Exception):
    pass


class Budget:
    def __init__(self,work=220000,seconds=1.3):
        self.left=work
        self.until=monotonic()+seconds

    def use(self,n=1):
        self.left-=n
        if self.left<0 or monotonic()>self.until:
            raise Limit


def minimum(d,key,cost):
    if key not in d or d[key]>cost:
        d[key]=cost


def join(a,b):
    return tuple(map(max,a,b))


def continuous(vector):
    return tuple(p if live else 0 for p,live in zip(vector,accumulate(vector,min)))


def organize(frames,direct):
    """Only validated current offers. Each account and proof is scoped to one product.
    Keep each round's identity cuts, with no backwards removal to repair a rank.
    """
    n=len(frames)
    out=[]
    for j in range(4):
        buyers=defaultdict(dict)
        for t,frame in enumerate(frames):
            shops={};groups={}
            for who,group,fen,key in frame[j]:
                if direct and who[3]!='linked':
                    continue
                shop=who[2]
                # Collision checks remove splits before pricing. If a future
                # identity rule violates this equivalence, abstain.
                if (not shop or shops.setdefault(shop,group)!=group
                    or groups.setdefault(group,shop)!=shop):
                    return None
                prices=buyers[who].setdefault(key,[0]*n)
                prices[t]=max(prices[t],fen)
        out.append({k:{o:tuple(xs) for o,xs in rows.items()} for k,rows in buyers.items()})
    return out


def snapshot(pages,n,include):
    """Mandatory explicit rows or all eligible rows. No per-rank picking."""
    ladders=[[{} for _ in pages] for _ in range(n)]
    offers=[[[] for _ in pages] for _ in range(n)]
    for j,buyers in enumerate(pages):
        for who,rows in buyers.items():
            for t in range(n):
                bids=[xs[t] for token,xs in rows.items() if xs[t] and (include or token is None)]
                if not bids:
                    break
                shop=who[2]
                ladder=ladders[t][j]
                ladder[shop]=max(ladder.get(shop,0),max(bids))
                offers[t][j].extend(bids)
    return [[sorted(d.values(),reverse=True) for d in row] for row in ladders],offers


def marks(books,g,cost):
    # Grouping is already finished. Indices are distinct internal placeholders.
    quote=ten.rate([[({'fen':p,'user':i},None) for i,p in enumerate(page)]
                   for page in books],g,cost)
    return quote[0] if quote else None


def money(xs):
    return [round(float(x),6) for x in xs]


def upper(books,offers,weights,spend):
    """Each subset's gross rank k <= the all-in gross rank k. Withdrawal
    rounding makes proceeds non-monotone. Take the greatest NET at any
    observed price <= that rank, including lower bids from the same account.
    Different rank maxima need not be simultaneously attainable.
    """
    if min(map(len,books))<5:
        return dict(blocks=['depth'],stage_excluded=True,line_excluded=True,stress_excluded=True)
    nets=[]
    for page,raw in zip(books,offers):
        curves={p:v.payouts(p) for p in set(raw)}
        nets.append([max(value for price,value in curves.items() if price<=k)
                     for k in page[2:5]])
    rev=[sum(w*x for w,x in zip(weights,rank)) for rank in zip(*nets)]
    base=[p-spend for p in rev]
    stress=[p-spend*F('1.01') for p in rev]
    floor=any(row[1]<12 for row in nets)
    def fails(z):
        return [r for r,b in zip((2,3,4),(z[0]<1,z[1]<=0,z[2]<0)) if b]
    return dict(base_234_usd=money(base),stress_234_usd=money(stress),
                blocks=['minimum_payout'] if floor else [],
                base_failed_ranks=fails(base),stress_failed_ranks=fails(stress),
                stage_excluded=floor or base[1]<-1,
                line_excluded=floor or bool(fails(base)),
                stress_excluded=floor or bool(fails(stress)))


def account_options(rows,n,budget):
    zero=(0,)*n
    states={rows.get(None,zero):0}
    # Do not truncate at a gap before processing all order masks for this buyer.
    for token,vector in rows.items():
        if token is None:
            continue
        budget.use(len(states))
        for a,c in list(states.items()):
            minimum(states,join(a,vector),c+1)
    clean={}
    for a,c in states.items():
        minimum(clean,continuous(a),c)
    return clean


def page_options(buyers,n,budget):
    # Union of offers within one shop. Another account can never repair an
    # absence in this account's history, even within the same shop.
    shops={}
    for who,rows in buyers.items():
        a=account_options(rows,n,budget)
        shop=who[2]
        if shop not in shops:
            shops[shop]=a
        else:
            merged={}
            budget.use(len(shops[shop])*len(a))
            for x,c in shops[shop].items():
                for y,d in a.items():
                    minimum(merged,join(x,y),c+d)
            shops[shop]=merged
    start=((),)*n
    states={start:0}
    # Process mandatory and high offers early to collapse identical top fives.
    ordered=sorted(shops.values(),key=lambda a:(len(a)>1,-max(max(x) for x in a)))
    remaining=sum(any(x[-1] for x in a) for a in ordered)
    for options in ordered:
        remaining-=any(x[-1] for x in options)
        nxt={}
        budget.use(len(states)*len(options))
        for s,c in states.items():
            for x,d in options.items():
                if len(s[-1])+bool(x[-1])+remaining<5:
                    continue
                k=tuple(tuple(sorted(b+(p,),reverse=True)[:5]) if p else b
                        for b,p in zip(s,x))
                minimum(nxt,k,c+d)
        states=nxt
    out={}
    for s,c in states.items():
        if all(len(b)==5 for b in s):
            minimum(out,tuple(b[2:5] for b in s),c)
    return out


def solve(pages,n,weights,spend,budget):
    """Exact minima over products. The controls couple products and dates.
    For product j let a,b be its weighted second and third cash amounts.
    The 45% rule is 11*a+9*b <= 9*sum(b), applied at every observation.
    Scale only by common integer denominators, never by displayed precision.
    """
    opts=[page_options(page,n,budget) for page in pages]
    best=dict.fromkeys(LEVELS)
    if any(not o for o in opts):
        return best
    stressed=spend*F('1.01')
    net={p:v.payouts(p) for o in opts for path in o for row in path for p in row}
    scale=lcm(spend.denominator,stressed.denominator,
              *(x.denominator for x in net.values()))*20
    base=int(spend*scale);stress=int(stressed*scale)
    options=[]
    for o,w in zip(opts,weights):
        q={}
        weighted={p:int(u*scale*w) for p,u in net.items()}
        for path,price in o.items():
            if any(net[row[1]]<12 for row in path):
                continue
            scores=[]
            for row in path:
                a,b,c=map(weighted.get,row)
                scores.extend((a,b,c,11*a+9*b))
            minimum(q,tuple(scores),price)
        if not q:
            return best
        options.append(sorted(q.items(),key=lambda x:x[1]))
    options.sort(key=len)
    # Suffix bounds may combine incompatible outcomes. Used only for pruning.
    width=4*n
    suffix=[None]*5
    suffix[4]=((0,)*width,0)
    for j in reversed(range(4)):
        tail,least=suffix[j+1]
        vals=zip(*(x for x,cost in options[j]))
        bound=tuple(max(tail[i],min(col)) if i%4==3 else tail[i]+max(col)
                    for i,col in enumerate(vals))
        suffix[j]=(bound,least+options[j][0][1])

    def add(x,y):
        return tuple(max(a,b) if i%4==3 else a+b for i,(a,b) in enumerate(zip(x,y)))

    def walk(j,acc,cost):
        budget.use()
        tail,least=suffix[j]
        optimistic=add(acc,tail)
        triples=[optimistic[t:t+4] for t in range(0,width,4)]
        if any(peak>9*b for a,b,c,peak in triples):
            return
        def line(limit):
            return all(a>=limit+scale and b>limit and c>=limit for a,b,c,peak in triples)
        possible=(all(b>=base-scale for a,b,c,peak in triples),line(base),line(stress))
        live=[k for k,ok in zip(LEVELS,possible) if ok and
              (best[k] is None or cost+least<best[k])]
        if not live:
            return
        if j==4:
            for k in live:
                best[k]=cost
            return
        for row,extra in options[j]:
            if all(best[k] is not None and cost+extra+suffix[j+1][1]>=best[k] for k in live):
                break
            walk(j+1,add(acc,row),cost+extra)

    walk(0,(0,)*width,0)
    return best


def lane(frames,g,cost,direct=True,budget=None):
    n=len(frames)
    data=organize(frames,direct)
    if data is None:
        return dict(status='unresolved_grouping',minimum_proofs=None)
    weights=[F(g,20)]*2+[F(10-g,20)]*2
    spend=(F(cost,1000)*F('1.039')+F('.35'))*v.CARRY
    explicit,_=snapshot(data,n,False)
    full,raw=snapshot(data,n,True)
    cuts=[]
    for i in range(n):
        cuts.append(dict(through=LABELS[i],explicit_only=marks(explicit[i],g,cost),
                         all_null_assumed=marks(full[i],g,cost),
                         max_depth=[len(b) for b in full[i]],
                         ceiling=upper(full[i],raw[i],weights,spend)))
    blocked={level:next((r['through'] for r in cuts if r['ceiling'][level+'_excluded']),None)
             for level in LEVELS}
    result=dict(cuts=cuts,excluded_by_ceiling_at=blocked,
                all_null_stress_every_read=all(
                    bool(x['all_null_assumed'] and x['all_null_assumed']['pressure_line_stress'])
                    for x in cuts),
                minimum_proofs=None)
    if all(blocked.values()):
        return dict(result,status='excluded_by_ceiling',minimum_proofs=dict.fromkeys(LEVELS))
    try:
        best=solve(data,n,weights,spend,budget or Budget())
    except Limit:
        return dict(result,status='search_incomplete')
    return dict(result,status='exact_for_fixed_order_terms',minimum_proofs=best)


def close(rounds,locked,chain):
    frames=[r.get('_exit_offers') for r in rounds[1:]]
    result=dict(scope='conditional_order_terms_only',used_for_selection=False,
        original_ten_only=True,execution_verified=False,real_ev_usd=None,
        added_observations=0,through=LABELS[len(frames)-1],complete=False)
    if not all(frames) or len(locked)!=10:
        return dict(result,status='missing_evidence')
    g=sum(r.family==0 for r in locked)
    cost=sum(r.cost for r in locked)
    direct=lane(frames,g,cost)
    any_mapped=any(w[3]!='linked' for f in frames for p in f for w,_,_,_ in p)
    return dict(result,status='conditional_only',
                complete=len(frames)==3 and chain['stop_reason']=='D_observed',
                locked_face_mills=cost,gallery=g,
                direct=direct,mapped_if_different=lane(frames,g,cost,False) if any_mapped else None)


def present(report):
    if not report or not report['complete']:
        return ''
    d=report['direct']
    when=d.get('excluded_by_ceiling_at',{}).get('stress')
    if when:
        return when+' 的同号组上限已排除加压过线。'
    if d['minimum_proofs'] is None:
        return '同号组的条件压力结果未定。'
    count=d['minimum_proofs']['stress']
    if count is None:
        return '按每张原单的期限结论保持一致估算，同号组无同时过加压线的组合。'
    return '同号组要同时满足加压线，至少需核实 '+str(count)+' 笔空到期单，仅为假设。'
