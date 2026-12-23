"""Offline necessary conditions for ten inputs. Top-only ceilings cannot certify depth."""
import argparse
from bisect import bisect_right
from collections import defaultdict
from fractions import Fraction
import json
from pathlib import Path
import sys
import zipfile
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
from core314 import BUY, SITE, SELL
from full_depth314 import read_member

GRADES=('Factory New','Minimal Wear','Field-Tested','Well-Worn','Battle-Scarred')
CUTS=(7,15,38,45)
GROUPS=('Cla_Normal','Cla_ST','Res_Normal','Res_ST','Mil_Normal','Mil_ST','Ind_Normal','Con_Normal')
EXCLUDE=('The Arabesque Collection','The Prisma 2 Collection')
T=np.array([0,.025,.05,.1,.2,.3,.5,.65,.8,1,1.25,1.5,1.75,2,2.25,2.5,2.75,3,3.5,4,4.5,5,
            6,7,8,9,10,12,15,18,22,27,32,40,50,65,80,100,130,160,200,250,325,400,500,650,800,
            1000,1250,1500,2000,2500,3200,4000,5000,7500,10000,15000,20000,30000,50000,100000])
EPS=1e-5


def load(z,v,code,group,drop_falak=False):
    stem='PYCSON_'+v+'_replay/'
    d=json.loads(read_member(z,stem+'app/schema.json'))
    book=json.loads(read_member(z,stem+'lab/pair312'+code+'.gz'))['top']
    level,variant=group.split('_')
    prefix='StatTrak™ ' if variant=='ST' else ''
    names={}
    outputs={}
    for tier,col,ins,outs in d:
        if tier!=level:continue
        assert col not in outputs
        outputs[col]=[(prefix+n,Fraction(str(a)),Fraction(str(b))) for n,a,b in outs]
        for n,a,b in ins:
            assert prefix+n not in names and a<b
            names[prefix+n]=(col,a,b)
    import gzip,io
    node=z.getinfo(stem+'lab/'+code+'312_'+group+'.gz')
    if node.file_size>40000000:raise ValueError('oversized')
    assets=set()
    labels=set()
    g=defaultdict(list)
    dropped=unmapped=0
    with z.open(node) as f,gzip.GzipFile(fileobj=f) as fin:
        for idx,line in enumerate(fin):
            if idx>=600000 or len(line)>512:raise ValueError('oversized')
            i,n,w,p,q,r=line.decode().rstrip().split('\t')
            base=n.rsplit(' (',1)[0]
            if drop_falak and base=='M4A4 | Falak':continue
            if base not in names:
                unmapped+=1
                continue
            col,a,b=names[base]
            price=min(int(p) or np.inf,(int(q) or np.inf) if float(r)>=90 else np.inf)/1000
            if not np.isfinite(price):
                dropped+=1
                continue
            wear=(float(w)*100-a)/(b-a)
            assert i not in assets and price>0 and -1e-6<=wear<=1+1e-6
            assets.add(i)
            labels.add(n)
            g[col].append((price,min(1.,max(0.,wear))))
    return g,{k:outputs[k] for k in g},book,dict(assets=len(assets),variants=len(labels),
        collections=len(g),unmapped=unmapped,excluded_offers=dropped)


def bands(outputs):
    edges={Fraction(0),Fraction(1)}
    for outs in outputs.values():
        for n,a,b in outs:
            edges.update((v-a)/(b-a) for v in CUTS if a<v<b)
    xs=sorted(edges)
    return list(zip(xs,xs[1:]))+[(xs[-1],xs[-1])]


def payouts(outputs,book,mean):
    result={}
    for col,outs in outputs.items():
        prices=[]
        for n,a,b in outs:
            stage=GRADES[bisect_right(CUTS,a+mean*(b-a))]
            prices.append(book.get(n+' ('+stage+')',0)/1000)
        if min(prices)*.9506*.98 >=12-1e-9:
            result[col]=sum(prices)*SELL/(10*len(prices))
    return result


def six(rows):
    # For t >= 0 the first six prices with the lowest adjusted cost
    # are sufficient to upper-bound any selection capped at six per series.
    from bisect import insort
    best=[]; kept=[]
    for p,w in sorted(rows):
        if len(best)==6 and w>=best[-1]:continue
        insort(best,w)
        best=best[:6]
        kept.append((p,w))
    p,w=np.array(kept).T
    arr=BUY*p+T[:,None]*w
    if len(kept)<6:
        arr=np.pad(arr,((0,0),(0,6-len(kept))),constant_values=np.inf)
    return np.partition(arr,5,axis=1)[:,:6]


def select(values,n):
    flat=values.reshape(len(T),-1)
    if flat.shape[1]<n:return np.full(len(T),-np.inf)
    return np.partition(flat,-n,axis=1)[:,-n:].sum(axis=1)


def run(g,outputs,book,shock=False):
    # All-platform minimum ask, single funding fee, lower wear bound and
    # concentration relaxed. Each t separately bounds gross net at any rank.
    costs={col:six(rows) for col,rows in g.items()}
    scores=defaultdict(list); viable=set()
    spans=bands(outputs)
    for lo,hi in spans:
        cash=payouts(outputs,book,(lo+hi)/2)
        viable.update(cash)
        if not cash:continue
        offset=10*float(hi)*T-.99-SITE+EPS
        for label,exclude in [('all',()),('no_arabesque',EXCLUDE[:1]),('neither',EXCLUDE)]:
            keys=[k for k in cash if k not in exclude]
            if len(keys)<2:continue
            vals=np.stack([cash[k]-costs[k] for k in keys],axis=1)
            bound=min(offset+select(vals,10))
            if np.isfinite(bound):scores[label].append((float(bound),float(lo),float(hi)))
            if label!='neither' or not shock:continue
            # Additional wear-constrained, zero-price inputs in one named series.
            # Allowing the other slots all six of that series only loosens the bound.
            for amount in (1,2,3):
                other=offset+select(vals,10-amount)
                for k in keys:
                    if k not in ('The Clutch Collection','The Snakebite Collection','The Kilowatt Collection',
                                 'The Fever Collection','The Fracture Collection','The Revolution Collection'):continue
                    for w in ([0.,.025,.05,.07,.10,.125,.15,.2,.3,.45] if amount==1 else [.15]):
                        value=min(other-amount*w*T)+amount*cash[k]
                        if np.isfinite(value):
                            tag=f'{k[4:-11]}_{amount}_{w:.3f}'
                            scores[tag].append((float(value),float(lo),float(hi)))
    return dict(bands=len(spans),covered_collections=len(viable),
                upper={label:max(vals) for label,vals in scores.items()},
                survive={label:sum(q[0]>=1 for q in vals) for label,vals in scores.items()
                         if label in ('all','neither','no_arabesque')})


def main():
    p=argparse.ArgumentParser()
    p.add_argument('archive312',type=Path);p.add_argument('archive313',type=Path)
    p.add_argument('--codes',default='ABCD');p.add_argument('--groups',nargs='+',default=GROUPS)
    args=p.parse_args()
    out={}
    for code in args.codes:
        v='313' if code=='D' else '312'
        with zipfile.ZipFile(args.archive313 if code=='D' else args.archive312) as z:
            out[code]={}
            for group in args.groups:
                g,o,b,meta=load(z,v,code,group)
                info=run(g,o,b,shock=group=='Cla_Normal')
                if group=='Cla_Normal':
                    alt,ex,book,_=load(z,v,code,group,drop_falak=True)
                    info['without_falak']=run(alt,ex,book)['upper'].get('all')
                out[code][group]=dict(**meta,**info)
                print(code,group,meta['assets'],meta['unmapped'],[round(info['upper'][k][0],3) if k in info['upper'] else None
                      for k in ('all','no_arabesque','neither')],file=sys.stderr,flush=True)
    print(json.dumps(out,ensure_ascii=False,indent=2))

if __name__=='__main__':
    main()
