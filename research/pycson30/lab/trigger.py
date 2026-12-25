"""Independently stress the cheapest two flexible arrivals on the 3.7 panel.
Never merge their hypothetical quotes into the archived inventory."""
import argparse
from pathlib import Path
import struct
import arrivals as ar

ind=ar.ind
C=ar.C
NAME='XM1014 | XOXO'


def check(data):
    items,ex,bids=data
    offers=sorted((.9*r.wear,r.price) for r in items if r.key[0]==NAME and .15<=.9*r.wear<.38)
    if not offers:
        raise ValueError('missing benchmark')
    low=min(p for w,p in offers)
    results=dict(stock=len(offers),cheapest=low,lowest_wears=offers[:2],scenarios=[])
    for wears in ((.151,.152),(.18,.19),(.26,.27)):
        def solve(price,selected,strict):
            new=[]
            for x in selected:
                signature=struct.pack('>f',x)
                new.append(ar.l.ro.Row('Snakebite',(NAME,signature),price,struct.unpack('>f',signature)[0]/.9))
            if len(set(x.key for x in items+new))!=len(items)+len(new):
                raise ValueError('non-unique example')
            z=ind.pick((items+new,ex,bids),strict=strict)
            if z is None or z['ask']-price*len(new)<5:
                raise ArithmeticError('requires nonlinear cost check')
            return z
        row=dict(example_wears=wears)
        for strict,label in [(False,'third'),(True,'policy')]:
            # If the omitted-unit bound is negative, every successful basket
            # needs both units. For a fixed pair above the deposit minimum,
            # cost increases with the pair price at the same rate for all picks.
            one=max(solve(.001,[x],strict)['score'] for x in wears)
            extreme=solve(.001,wears,strict)
            if one>=-1e-4 or extreme['score']<=0:
                raise ArithmeticError('no positive pair boundary')
            cap=.002+extreme['score']/C.buy
            z=solve(cap/2,wears,strict)
            if abs(z['score'])>2e-5 or solve(cap/2+.005,wears,strict)['score']>=0:
                raise ArithmeticError('price check failed')
            row[label]=dict(pair_limit=cap,discount=1-cap/(2*low),mix=z['mix'],net=z['net'],
                            peak=z['peak'],mean=z['mean'],inputs=z['inputs'],other8=z['ask']-cap,
                            one_at_mill=one,three_quotes=sum(len(v)>=3 for w,v in z['depth'].values()),
                            exits=len(z['depth']),at_1_10=solve(1.1,wears,strict)['net'])
        results['scenarios'].append(row)
    return results


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('reports',nargs='+',type=Path)
    args=p.parse_args()
    if args.out.suffix!='.json' or args.out.resolve() in {a.resolve() for a in args.reports}:
        p.error('separate output required')
    data,=[data for kind,data,_ in ind.panels(args.folder,args.reports) if kind=='PYCSON37']
    ind.reviewloop.write_json(args.out,check(data))
