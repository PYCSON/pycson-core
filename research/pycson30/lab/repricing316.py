"""Offline 3.15.4 stress. Uniform price cuts on at most k actual W lots.
No identities or individual prices leave the solver. Dollars unless stated.
"""
from itertools import product
from pathlib import Path
import json
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'app'))
import desk315 as d

e,p=d.e,d.p


def layers(seq, k, bps, lo, hi, nmax):
    # Prefix DP. A row can be skipped, included at list price, or
    # included at a discount. Equal (size, discount count) states have
    # the same future pool. Never use a row twice.
    pool=sorted(seq,key=lambda x:(x.price,x.norm))
    data=[[() for _ in range(nmax+1)] for t in range(k+1)]
    data[0][0]=e.ZERO
    for j,x in enumerate(pool,1):
        for n in range(min(nmax,j),0,-1):
            for t in range(min(k,n)+1):
                full=x.price*10000
                cheap=x.price*(10000-bps)
                old=data[t][n]
                more=tuple((cost+full,w+x.norm,lots+(x,)) for cost,w,lots in data[t][n-1])
                if t:
                    more+=tuple((cost+cheap,w+x.norm,lots+(x,)) for cost,w,lots in data[t-1][n-1])
                if more:
                    data[t][n]=e.trim(old+more,lo,hi)
    return data


SLOPES=tuple(int(x*10000000) for x in (-100,-50,-25,-10,-5,-1,0,1,2,3,4,5,6,7,8,9,10,11,12,14,16,18,20,22,24,26,28,30,35,40,45,50,60,70,80,100,125,150,200,250,500))

def projection(col):
    return [min(c*e.UNIT+s*u for c,u,x in col) for s in SLOPES]

def combine(cols,lo,hi,tilts):
    # Sorted minimum-cost traversal over independently trimmed supports.
    if any(not col for col in cols):
        return None
    cols=sorted(cols,key=len)
    suffix=[(0,0,0)]
    for col in reversed(cols):
        cost,l,h=suffix[-1]
        suffix.append((cost+col[0][0],l+min(x[1] for x in col),h+max(x[1] for x in col)))
    acc=[0]*len(SLOPES)
    supports=[acc]
    for col in reversed(cols):
        acc=[x+y for x,y in zip(acc,tilts[id(col)])]
        supports.append(acc)
    best=None
    def visit(i,cost,wear,items):
        nonlocal best
        j=len(cols)-i
        floor,l,h=suffix[j]
        if wear+l>=hi or wear+h<lo or best and cost+floor>=best[0]:
            return
        if best and any(q+s*(wear-(hi if s>=0 else lo)) >= (best[0]-cost)*e.UNIT
                        for s,q in zip(SLOPES,supports[j])):
            return
        if not j:
            best=cost,items
            return
        for extra,u,x in cols[i]:
            if best and cost+extra+suffix[j-1][0]>=best[0]:
                break
            visit(i+1,cost+extra,wear+u,items+x)
    visit(0,0,0,())
    return best


def stress(desk,bps,k=2):
    if (not desk.routes or desk.held or type(bps)!=int or not 0<=bps<=10000
            or type(k)!=int or not 0<=k<=2):
        raise ValueError('route or cut')
    high=max(q[4][1] for q in desk.routes)
    # One trimming rule valid in every window: narrowest width and
    # largest possible right endpoint (so the surrogate low >= each low).
    low=high-min(q[4][1]-q[4][0] for q in desk.routes)
    tables={g:layers(desk.decks[g],k,bps,low,high,9) for g in d.ORDER}
    tilts={id(col):projection(col) for family in tables.values() for layer in family for col in layer if col}
    plans=[[] for _ in range(k+1)]
    for mix,weights,inc,caps,(lo,hi),cash in desk.routes:
        active=[g for g in d.ORDER if mix[g]]
        for split in product(*(range(min(k,mix[g])+1) for g in active)):
            t=sum(split)
            if t>k:continue
            cols=[tables[g][j][mix[g]] for g,j in zip(active,split)]
            if any(not c for c in cols):continue
            # Weak duality for the weighted wear bound. Any slope is valid.
            support=max(sum(q)-s*(hi if s>=0 else lo) for s,q in zip(SLOPES,zip(*(tilts[id(c)] for c in cols))))
            floor=d.bill(support/e.UNIT/10000)
            value=(inc[1]-desk.extra,caps[1])
            ceiling=tuple(x-floor for x in value)
            plans[t].append((ceiling,cols,mix,inc,(lo,hi),value,dict(zip(active,split))))
    out={}
    for t,pp in enumerate(plans):
        best=[-float('inf')]*2
        wins=[None,None]
        checked=0
        skipped=[-float("inf")]*2
        for ub,cols,mix,inc,(lo,hi),value,split in sorted(pp,key=lambda v:-v[0][0]):
            if all(a<b-1e-9 for a,b in zip(ub,best)):
                skipped=[max(a,b) for a,b in zip(skipped,ub)]
                continue
            checked+=1
            sol=combine(cols,lo,hi,tilts)
            if sol is None:continue
            cost,chosen=sol
            if (len(set(x.key for x in chosen))!=10 or
                not lo<=sum(x.norm for x in chosen)<hi):
                raise ArithmeticError('reuse or wear')
            cut=0
            for g,n in mix.items():
                prices=sorted([x.price for x in chosen if p.group_of(x)==g],reverse=True)
                if len(prices)!=n:raise ArithmeticError('mix')
                cut+=sum(prices[:split.get(g,0)])
            if cost!=sum(x.price for x in chosen)*10000-cut*bps:
                raise ArithmeticError('reprice')
            paid=d.bill(cost/10000)
            net=[v-paid-desk.extra for v in inc]
            for j,cap in enumerate(value):
                v=cap-paid
                if v<=best[j]:continue
                best[j]=v
                wins[j]=dict(mix=d.code(mix),objective=round(v,8),
                    net=[round(y,8) for y in net],cut_face_usd=cut/1000 if t==2 else None)
        # Solved plans were exhaustive, skipped plans have a proven upper bound.
        # For nonnegative cuts the same optimum applies to AT MOST t.
        for row,value,bound in zip(wins,best,skipped):
            if row:
                row.update(upper=round(max(value,bound),8),gap=max(0.,bound-value))
        out[str(t)]=dict(q3=wins[0],joint=wins[1],plans=len(pp),searched=checked)
    return out


def load(data):
    rows,book,*_=d.checked(data)
    if data['market_calls'] or any(x.site!='W' for x in rows):
        raise ValueError('W-only')
    return d.Desk(rows,book,data['extra'])


if __name__=='__main__':
    desk=load(json.loads(Path(sys.argv[1]).read_text(encoding='utf8')))
    for bps in (list(map(int,sys.argv[2:])) or [0,2000,3000,5000]):
        print(json.dumps({str(bps):stress(desk,bps,2 if bps else 0)}),flush=True)
