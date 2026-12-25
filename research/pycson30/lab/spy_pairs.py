"""Price every pair against an eight-unit wear/cost frontier on the D panel.
This bounded diagnostic applies only to the stated four titles and outcome band.
"""
import argparse
from bisect import bisect_left
from itertools import combinations
import math
from pathlib import Path
import spy_replay as sp

C=sp.C


def trim(rows):
    frontier=[]
    best=math.inf
    for wear,cost in sorted(rows):
        if cost<best:
            frontier.append((wear,cost))
            best=cost
    return frontier


def frontier(items,count):
    # Counts descend so a single physical item cannot fill two slots.
    cells=[[(0.,0.)]]+[[] for _ in range(count)]
    for w,p in items:
        for n in range(count,0,-1):
            cells[n]=trim(cells[n]+[(x+w,y+p) for x,y in cells[n-1]])
    return cells[count]


def schedule(data,site):
    rows,ex,book=data
    options={}
    gross=0.
    low=0.
    high=1.
    for g,(count,title) in sp.INPUT.items():
        offers=[]
        for u,v,w,name in rows[g]:
            p={'both':min(u,v),'Market':v,'W':u}[site]
            if title==name and math.isfinite(p):
                offers.append((w,p))
        if len(offers)<count:
            return None
        options[g]=offers
        for name,a,h in ex[g]:
            q=book[name+' (Field-Tested)'][0]
            gross+=q*count/(10*len(ex[g]))
            low=max(low,(.15+sp.l.ro.GUARD-a)/(h-a))
            high=min(high,(.38-sp.l.ro.GUARD-a)/(h-a))
    if sum(min(w for w,p in offers)*sp.RATIO[g] for g,offers in options.items())<10*low:
        raise ValueError('two-sided window cannot use a one-sided frontier')
    combos=[(0.,0.)]
    for g,offers in options.items():
        if g!=sp.FOCUS:
            layer=frontier(offers,sp.RATIO[g])
            combos=trim([(w+v,p+q) for w,p in combos for v,q in layer])
    # In two-site mode, one focal unit at each site is assumed for
    # prospective pricing. Ignoring a possible unused minimum is optimistic.
    # The selected D witness is checked separately using the actual ledger.
    fixed=C.fixed+C.site*(1+int(site=='both'))
    budget=(gross*C.sell-fixed)/C.buy
    eligible=[]
    def threshold(wear):
        j=bisect_left(combos,(10*high-wear,))-1
        if j<0:
            return None
        w,base=combos[j]
        if not low<=(w+wear)/10<high:
            raise ArithmeticError('exit band')
        return dict(other=base,mean=(w+wear)/10,even=budget-base,first_one=budget-base-1/C.buy,
                    even_if_all_bids_fall_5pct=budget-base-.05*gross*C.sell/C.buy)
    for (a,p),(b,q) in combinations(options[sp.FOCUS],2):
        z=threshold(a+b)
        if not z:
            continue
        total=p+q
        eligible.append(dict(z,posted_pair=total,
                             posted=(z['even']-total)*C.buy,
                             one20=(z['even']-total+.2*max(p,q))*C.buy,
                             two20=(z['even']-.8*total)*C.buy))
    if not eligible:
        return None
    return dict(anchors=len(options[sp.FOCUS]),feasible_pairs=len(eligible),frontier=len(combos),
                gross=gross,observed_best=max(v['posted'] for v in eligible),
                single_best=max(v['one20'] for v in eligible),
                two_best=max(v['two20'] for v in eligible),
                first_one_pairs=[sum(v[x]>=1. for v in eligible) for x in ('posted','one20','two20')],
                # New WW pairs. Fatal Glitch has raw range [0,1]. The other
                # eight are different titles so cannot duplicate these items.
                by_raw_wear_sum={str(x):threshold(x) for x in (.77,.80,.82,.84,.86,.89)})


def run(folder):
    data=sp.nf.cs.load(folder,'D','Cla_Normal')
    result={}
    for site in ('both','W','Market'):
        curve=schedule(data,site)
        example,_=sp.replay(data,site)
        if abs(curve['observed_best']-example['first_posted'])>1e-5:
            raise ArithmeticError('independent price mismatch')
        result[site]=curve
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    args=p.parse_args()
    if args.out.suffix!='.json':
        p.error('separate output required')
    sp.nf.ind.reviewloop.write_json(args.out,run(args.folder))
