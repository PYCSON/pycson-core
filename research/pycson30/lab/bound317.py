"""Offline all-grade exclusion screen. An archived best bid is only an upper
bound for deeper ranks in THAT snapshot. Never synthesize a quote ladder.
"""
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np

import ladder314
import surface314

RATE = 1.039*(1+.05*14/365)
SLOPES = np.r_[-np.geomspace(.1,500,85)[::-1],0.,np.geomspace(.1,500,85)]


def maximum(groups, prices, lo, hi, slopes=SLOPES):
    """For any feasible ten, total wear is between 10*lo and 10*hi.
    At slope s, the ten best (revenue - paid - s*wear) plus s times
    the favorable endpoint dominate those ten. The minimum of upper
    bounds is still an upper bound. Discard no SKU on phase-one price.
    """
    if not 0<=lo<hi<=1 or not prices:
        raise ValueError('region')
    stack=np.hstack([groups[g]-p for g,p in prices.items()])
    if stack.shape[1]<10:
        return None
    vals=10*slopes*np.where(slopes>0,hi,lo)-np.partition(stack,9,axis=1)[:,:10].sum(axis=1)-.35
    return float(vals.min())


def screen(archive,ver,key,kind):
    scope=json.loads((Path(__file__).resolve().parents[1]/'app'/'scope316.json').read_text(encoding='utf8'))
    x,ex,b=surface314.read(archive,str(ver),key,'Cla_'+kind,verify_panel=True)
    def family(g):
        return g.removeprefix('The ').removesuffix(' Collection')
    x={g:v for g,v in x.items() if family(g) in scope}
    if set(map(family,x))!=set(scope):
        raise ValueError('coverage')
    out={g:[(n,float(a)/100,float(h)/100)for n,a,h in ex[g]] for g in x}
    if any(len(pair)!=2 for pair in out.values()):
        raise ValueError('outcome count')
    # Best visible order, net of modelled selling expense. Never used in live scoring.
    m={t:[(v/1e3*.955647-.99)*.99]for t,v in b.items() if (v/1e3*.955647-.99)*.99>=12}
    groups={}
    for g,xs in x.items():
        p,q,w=np.asarray([r[:3] for r in xs]).T
        tilt=np.minimum(p,q)[None,:]*RATE+w[None,:]*SLOPES[:,None]
        groups[g]=np.partition(tilt,9,axis=1)[:,:10] if len(xs)>=10 else tilt
    scores=[]
    for lo,hi,active in ladder314.windows(out,m,1,False):
        prices={g:sum(m[t][0] for t in names)/20 for g,names in active.items()}
        val=maximum(groups,prices,lo,hi)
        if val is not None:
            scores.append((val,lo,hi,active))
    val,lo,hi,active=max(scores,key=lambda z:z[0])
    return dict(groups=len(x),items=sum(map(len,x.values())),windows=len(scores),
                over_minus_one=sum(v>=-1 for v,*_ in scores),positive=sum(v>0 for v,*_ in scores),
                max_upper=val,region=[lo,hi],eligible_families=sorted(map(family,active)))


def run(folder):
    result={}
    for key in 'ABCD':
        ver=312 if key in 'AB' else 313
        with ZipFile(Path(folder)/('PYCSON_'+str(ver)+'_replay.zip')) as z:
            result[key]={kind:screen(z,ver,key,kind) for kind in ('Normal','ST')}
    return result


if __name__=='__main__':
    print(json.dumps(run(sys.argv[1]),ensure_ascii=False,indent=2,allow_nan=False))
