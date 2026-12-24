"""Audit old price bases on the same observations. No API calls, live orders or IDs."""
from pathlib import Path
from zipfile import ZipFile
import json
import argparse
from collections import Counter
from scipy.optimize import minimize_scalar
import numpy as np
import costscreen as cs
from costscreen import l
import report314 as rr
import target314 as model

BASES={'gross':cs.GROSS,'wallet2':cs.WALLET,'wallet6':cs.NO_APP,
       'card_reference':cs.CARD,'original_stress':l.LEGACY}


def ledger(ask,gross,n=1):
    """One venue. Allocate fixed charges once. Does not guarantee redemption."""
    if min(ask,gross)<0 or type(n)!=int or n<1:
        raise ValueError('invalid cash flow')
    return {name:round(gross*r.sell-r.cost([ask*n])/n,9) for name,r in BASES.items()}


def unpack314(raw,schema):
    fx,extra=raw['fx'],raw['extra']
    # This audit takes only the original W-only single round.
    if len(raw['rounds'])!=1 or extra!=0:
        raise ValueError('expected original single panel')
    round_=rr.review(raw['rounds'][0],fx,extra)
    offers={}
    for t,x,site,usd in round_['offers']:
        if site!='W' or abs(usd*1000-round(usd*1000))>1e-6:
            raise ValueError('expected single market, mill prices')
        tag='P' if t=='M' and x>=.38 else t
        offers[len(offers)]=[round(usd*1000),l.c.CATALOG[tag],x]
    rows,ex,_,_=l.unpack(dict(frame=dict(d=offers),format='PYCSON37',books={}),schema)
    names={l.c.EXITS[k[0]][int(k[1])]+' (Field-Tested)':k for k in round_['bids']}
    return rows,ex,*({n:[v/1000 for v in round_[cat][k]] for n,k in names.items()}
                     for cat in ('bids','distinct'))


def depth_replay(paths,schema):
    out={}
    seen=set()
    for path in sorted(paths,key=lambda x:x.name):
        d=json.loads(path.read_text(encoding='utf-8-sig'))
        data=d.get('samples') or [d.get('sample',d)]
        for sample in data:
            key=sample['format']
            ident=key,sample.get('utc','')
            if ident in seen:
                raise ValueError('duplicate observation')
            seen.add(ident)
            if key=='PYCSON314.1':
                rows,ex,b,k=unpack314(d,schema)
            else:
                rows,ex,b,k=l.unpack(sample,schema)
            entry=dict(known_three=sum(len(q)>=3 for q in k.values()))
            # Remove the floor and concentration screen here. This enlarges
            # the attainable set to falsify an optimistic wallet hypothesis.
            for tag,rate in BASES.items():
                z=l.solve(rows,ex,b,k=3,basis=rate,without=('Prisma 2',))
                if z is None:
                    entry[tag]=None
                    continue
                gross=sum(w*v[2] for w,v in z['depth'].values())
                assert abs(ledger(z['ask'],gross)[tag]-z['score'])<1e-7
                assert abs(sum(w for w,_ in z['depth'].values())-1)<1e-7
                assert not {'Prisma 2','Arabesque'}&z['mix'].keys()
                entry[tag]=round(z['score'],8)
                if tag=='wallet2':
                    entry.update(ask=round(z['ask'],6),gross3=round(gross,8),
                                 mix=z['mix'],inputs=z['inputs'],
                                 ranks=[round(t,8) for t in z['net'][:3]])
            out.setdefault(key,[]).append(entry)
    return out


def multi(rows,book,profile,mode):
    """All n baskets must have the same output profile. A single average
    instead of n separate wear constraints can only understate the cost.
    The same top quote is generously granted for every output every time.
    """
    mix=profile['allocation']
    lo,hi=model.limits(profile)
    size=Counter(x[0] for x in profile['outputs'].values())
    gross=sum(book[n][0]*mix[g]/(10*size[g]) for n,(g,*_) in profile['outputs'].items())
    pool=dict(cs.prices({g:rows[g] for g in mix},mode))
    cap=min(len(pool[g][0])//count for g,count in mix.items())
    results=[]
    for n in range(1,cap+1):
        def bound(t):
            total=0.
            for g,qty in mix.items():
                p,w,_=pool[g]
                k=n*qty
                total+=np.partition(p+t*w,k-1)[:k].sum()
            return total-t*10*n*(hi if t>0 else lo)
        probe=minimize_scalar(lambda x:-bound(x),bounds=(-200.,200.),method='bounded')
        # Any one slope suffices for a lower bound. No optimality assumption.
        minask=float(max(bound(0.),bound(probe.x))-1.e-7)
        results.append(dict(n=n,ask_lower=minask/n,
                            upper=gross*cs.CARD.sell-cs.CARD.cost([minask])/n))
    return dict(gross=gross,maximum_by_supply=cap,head=results[:6],
                peak=max(results,key=lambda x:x['upper']))


def fixed_panels(root):
    def read(i):
        return json.loads(next(root.glob('*3.14.'+str(i)+'/aggregate.json')).read_text(encoding='utf8'))
    old=read(8)['wide']
    panels=read(11)
    data={}
    for code in 'ABCD':
        pair=panels[code]['baseline']
        other=old[code]['profiles']['weave']
        assert pair['venue']=='W' and other['venues']=={'W':10}
        data[code]={}
        for name,z in [('spectrum',pair),('weave',other)]:
            ask=round((z['cost']-.99-l.c.SITE)/l.c.BUY,3)
            gross=(z['net'][0]+z['cost'])/l.c.SELL
            # Validate reconstructed prices against the original fee model.
            ref=ledger(ask,gross)
            assert abs(ref['original_stress']-z['net'][0])<1e-6
            assert z['net'][1:3]==[None,None]
            if name=='weave':
                assert abs(.2*sum(z['top'][:3])+.4/3*sum(z['top'][3:])-gross)<1e-6
            data[code][name]=dict(ask=ask,gross=round(gross,8),q1_only=ref,q2=None,q3=None)
    return data


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('folder',type=Path)
    parser.add_argument('out',type=Path)
    parser.add_argument('reports',type=Path,nargs='+')
    args=parser.parse_args()
    with ZipFile(args.folder/'PYCSON_313_replay.zip') as z:
        schema=json.loads(z.read('PYCSON_313_replay/app/schema.json'))
    fixed=fixed_panels(Path(__file__).resolve().parents[1]/'milestones')
    rows,ex,book=cs.load(args.folder,'D','Res_ST')
    scale={name:{mode:multi(rows,book,model.PROFILES[name],mode) for mode in ['W','pooled_bound']}
           for name in ('weave','spectrum')}
    actual=depth_replay(args.reports,schema)
    for kind,items in actual.items():
        print(kind,len(items),{k:max(x[k] for x in items) for k in BASES})
    args.out.write_text(json.dumps(dict(fixed=fixed,scale=scale,actual=actual),
                                  indent=2,allow_nan=False,ensure_ascii=False)+'\n',encoding='utf8')
