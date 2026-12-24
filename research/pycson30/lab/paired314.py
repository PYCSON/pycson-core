"""Same-sample 3.7 / 3.9 depth and optimistic replacement budgets. Offline only."""
from collections import Counter
from itertools import combinations_with_replacement
from pathlib import Path
from functools import lru_cache
import argparse, json, math, struct, zipfile

import rolling314 as ro


def panel37(path, archive):
    with zipfile.ZipFile(archive) as z:
        schema=json.loads(z.read('PYCSON_313_replay/app/schema.json'))
    groups={'The Clutch Collection':'A','The Snakebite Collection':'M','The Kilowatt Collection':'Z'}
    catalog={}
    exits={}
    for tier,group,ins,outs in schema:
        if tier=='Cla' and group in groups:
            g=groups[group]
            catalog.update({name:(g,a/100,b/100) for name,a,b in ins})
            exits[g]=[(name,a/100,b/100) for name,a,b in outs]
    ro.validated(len(exits)==3 and all(len(x)==2 for x in exits.values()))
    for sample in json.loads(path.read_text(encoding='utf-8-sig'))['samples']:
        ro.validated(sample['mode']=='Cla_Normal')
        items={}
        for price,name,w in sample['frame']['d'].values():
            base,suffix=name.rsplit(' (',1)
            if base not in catalog:
                continue
            g,a,b=catalog[base]
            k=ro.GRADES.index(suffix[:-1])
            f=float(w)
            ro.validated(a<=f<=b and ro.EDGES[k]<=f<=ro.EDGES[k+1] and price>0)
            key=base+'#'+struct.pack('>f',f).hex()
            if key not in items or price/1000<items[key].price:
                items[key]=ro.Row(g,key,price/1000,(f-a)/(b-a))
        prices={}
        seen=set()
        for name,book in sample['books'].items():
            orders=[]
            for rec in book['orders']+book['unknown_quotes']:
                if rec['filters'] is not None or rec['remaining']<=0:
                    continue
                ro.validated(rec['tag'] not in seen and rec['price']>0)
                seen.add(rec['tag'])
                orders.append(rec['price']/1000)
            prices[name]=sorted(orders,reverse=True)[:3]
        yield items,prices,ro.regions('st',prices,exits,'')


def gifted(items,prices,index):
    # Upper bound for ANY k new materials in the covered shapes. Even allow
    # their normalized wear to vary continuously between 0 and 1, cost zero.
    pool=ro.Pool(items,'st')
    lower=lru_cache(None)(pool.lower)
    maxima=[[-math.inf,-math.inf] for _ in range(4)]
    counts=Counter({g:6 for g in index})
    for pat,targets,lo,hi in ro.shapes(index,counts):
        cash,peak,safe=ro.receipts(targets,prices)
        for k in range(4):
            for free in combinations_with_replacement(dict(pat),k):
                if any(free.count(g)>n for g,n in pat):
                    continue
                need=tuple((g,n-free.count(g)) for g,n in pat if n>free.count(g))
                if any(n>pool.counts[g] for g,n in need):
                    continue
                ask=lower(need,max(0.,lo-k/10),hi)
                if not math.isfinite(ask):
                    continue
                amount=ro.cost(max(0.,ask),0.)
                maxima[k][0]=max(maxima[k][0],cash[2]-amount)
                if safe and peak<=.45:
                    maxima[k][1]=max(maxima[k][1],min(cash[1]-1,cash[2])-amount)
    return [[x if math.isfinite(x) else None for x in pair] for pair in maxima]


def replacement(items,prices,index):
    """Most generous feasible budget for TWO ideal inputs in one venue.
    Choose eight real listings, allow normalized wear of each new item in [0,1].
    Also quote the cheapest observed qualifying pair at the fixed eight, if any.
    """
    pool=ro.Pool(items,'st')
    candidates=[]
    for pat,targets,lo,hi in ro.shapes(index,Counter({g:6 for g in index})):
        cash,peak,safe=ro.receipts(targets,prices)
        if not safe or peak>.45:
            continue
        limit=min(cash[1]-1,cash[2])
        if limit<ro.cost(5.,0.):
            continue
        budget=(limit-ro.cost(5.,0.))/ro.c.BUY+5
        for two in combinations_with_replacement(dict(pat),2):
            if any(two.count(g)>n for g,n in pat):
                continue
            need=tuple((g,n-two.count(g)) for g,n in pat if n>two.count(g))
            if any(n>pool.counts[g] for g,n in need):
                continue
            relaxed=pool.lower(need,max(0.,lo-.2),hi)
            if budget>relaxed:
                candidates.append((budget-relaxed,budget,need,two,lo,hi,targets))
    best=0.
    result=None
    for upper,budget,need,two,lo,hi,targets in sorted(candidates,reverse=True):
        if best>=upper:
            break
        eight=pool.choose(need,max(0.,lo-.2),hi)
        if not eight:
            continue
        cap=budget-sum(r.price for r in eight)
        if cap<=best:
            continue
        best=cap
        wear=sum(r.wear for r in eight)
        low=max(0.,10*lo-wear)
        high=min(2.,10*hi-wear)
        ro.validated(low<high)
        blocked={r.key for r in eight}
        cheap=math.inf
        for x in pool.by[two[0]]:
            if x.key in blocked or x.price>=cheap or x.wear>=high:
                continue
            for y in pool.by[two[1]]:
                if x.price+y.price>=cheap:
                    break
                if y.key not in blocked and y.key!=x.key and low<x.wear+y.wear<high:
                    cheap=x.price+y.price
                    break
        result=dict(eight=dict(Counter(x.group for x in eight)),pair=list(two),
                    eight_ask=budget-cap,cap=cap,sum_wear=[low,high],
                    observed_pair=cheap if math.isfinite(cheap) else None,
                    grades=dict(Counter(n.rsplit(' (',1)[-1][:-1] for n,p in targets)))
    return result


def half_bound(items,prices,index):
    """Distinct listings, at most two half-price discounts, freely reassigned.
    At each slope a DP either skips a listing, pays full, or pays half once.
    Combine groups BEFORE choosing the tightest supporting slope.
    """
    import numpy as np
    from itertools import product
    pool=ro.Pool(items,'st')
    t=pool.t
    dp={}
    for g,rows in pool.by.items():
        a=np.full((7,3,len(t)),np.inf)
        a[0,0,:]=0.
        for x in rows:
            prev=a[:-1].copy()
            penalty=t*x.wear
            a[1:]=np.minimum(a[1:],prev+x.price+penalty)
            a[1:,1:]=np.minimum(a[1:,1:],prev[:,:-1]+x.price/2+penalty)
        dp[g]=a
    @lru_cache(None)
    def curves(pat):
        return np.minimum.reduce([sum(dp[g][n,k] for (g,n),k in zip(pat,ks))
               for ks in product(*(range(min(n,2)+1) for g,n in pat)) if sum(ks)==2])
    best=-math.inf
    for pat,targets,lo,hi in ro.shapes(index,pool.counts):
        ask=np.max(curves(pat)-10*t*np.where(t>=0,hi,lo))-ro.TOL
        net=ro.receipts(targets,prices)[0][2]-ro.cost(ask,0.)
        best=max(best,net)
    return best if math.isfinite(best) else None


def solve(items,prices,index,st):
    win,stats=ro.optimize(items,'st',prices,0.,independent=st,index=index)
    best=win['third']
    result=dict(half_upper=half_bound(items,prices,index),two=replacement(items,prices,index),inputs=len(items),eligible=sum(len(q)==3 for q in prices.values()),
                stats=stats,base=ro.public(best),independent=ro.public(win.get('independent')),
                free_upper=gifted(items,prices,index))
    if best:
        ro.validated(best.net[2]<=result['free_upper'][0][0]+1.e-6)
        result.update(floor=best.safety,asks=sum(x.price for x in best.picked),
                      weighted_bids=[(v+best.total)/ro.c.SELL for v in best.net])
    return result


def run(old37,old39,archive,path):
    out={'37':[],'39':[]}
    for key,frames in [('37',panel37(old37,archive)),('39',(
            (fr.items,fr.prices,ro.regions('st',fr.prices)) for fr in ro.load(old39)[2]))]:
        for items,prices,index in frames:
            row=solve(items,prices,index,key=='39')
            out[key].append(row)
            print(key,row['inputs'],row['base'],row['free_upper'],flush=True)
    path.write_text(json.dumps(out,indent=2,allow_nan=False)+'\n',encoding='utf8')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for key in ['old37','old39','archive','path']:
        parser.add_argument(key,type=Path)
    run(**vars(parser.parse_args()))
