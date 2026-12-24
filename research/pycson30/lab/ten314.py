"""Three independent pools, four archival panels, separate observed-depth replay.
No order extrapolation. Only the archive reader and the offline solver use SciPy.
"""
import argparse
import json
import math
import zipfile
from collections import Counter
from pathlib import Path

import ladder314 as l
import surface314 as s
from sets314 import SETS, profile as get_profile


def panel(z, version, code, label):
    """s.read already merges the two asks by base name and binary32 wear."""
    p=get_profile(label)
    rows,outs,book=s.read(z,str(version),code,p['group'])
    groups={f'The {g} Collection':g for g,*_ in p['inputs'].values()}
    exits={g:[(n,float(a/100),float(b/100)) for n,a,b in outs[h]] for h,g in groups.items() if h in outs}
    items=[(g,i,title,a,b,w) for h,g in groups.items()
           for i,(a,b,w,title) in enumerate(rows.get(h,()))]
    # Necessary condition for the third order to pass the cash floor.
    bids={n:[v/1000] for n,v in book.items() if v/1000*.9506*.98>=12}
    return items,exits,bids


def compare(data,label,wide):
    items,exits,bids=data
    profile=get_profile(label)
    book={n:q for n,q in bids.items() if wide or n in profile['outputs']}
    real=[]
    pooled=[]
    for g,i,title,a,b,w in items:
        if not wide and title not in profile['inputs']:
            continue
        for site,price in [('W',a),('Market',b)]:
            if math.isfinite(price):
                real.append(l.ro.Row(g,(title,i,site),price,w))
        pooled.append(l.ro.Row(g,(title,i),min(a,b),w))
    site_best={site:l.solve([r for r in real if r.key[-1]==site],exits,book,1)
               for site in ['W','Market']}
    envelope=l.solve(pooled,exits,book,1)
    if not envelope:
        return None
    # Charging only one platform to the cheaper price of each item is
    # optimistic. Two active sites must pay at least one more site fee.
    single=max((v['score'] for v in site_best.values() if v),default=-math.inf)
    bound=envelope['score']-l.c.SITE
    if bound>single-1e-6:
        site_best['both']=l.solve(real,exits,book,1,mixed=True)
        if site_best['both']:
            l.c.check(site_best['both']['score']<=bound+1e-5)
    site,win=max(((k,v) for k,v in site_best.items() if v),key=lambda pair:pair[1]['score'])
    l.c.check(win['score']<=envelope['score']+1e-5)
    result=dict(items=len(pooled),groups=dict(Counter(r.group for r in pooled)),
                unique_titles=len(set(r.key[0] for r in pooled)),venue=site,
                first={k:v['score'] if v else None for k,v in site_best.items()},
                mixed_ceiling=bound,net1=win['score'],mix=win['mix'],total=win['cost'],
                inputs=win['inputs'],mean=win['mean'],outcomes=win['depth'],peak1=win['peak'],
                necessary_to_minus_one=max(0.,-1-win['score'])/l.c.BUY,
                necessary_to_gate=max(0.,1-win['score'])/l.c.BUY)
    if not wide:
        # Optimistic one-site cost for pooled coupons. A positive upper bound
        # alone can never count as a passed order or even a feasible basket.
        for name,count,frac in [('two_half',2,.5),('one_free',1,1.),('two_free',2,1.)]:
            b=l.solve(pooled,exits,book,1,coupons=count,fraction=frac)
            result[name+'_upper1']=b['score']
    return result


def panels(folder):
    for code in 'ABCD':
        version=313 if code=='D' else 312
        with zipfile.ZipFile(folder/f'PYCSON_{version}_replay.zip') as z:
            for label in SETS:
                data=panel(z,version,code,label)
                for wide in (False,True):
                    value=compare(data,label,wide)
                    yield dict(panel=code,pool=label,scope='full' if wide else 'watch',value=value)
                if label=='normal':
                    yield dict(panel=code,pool=label,scope='alt',value=compare(data,'normal_alt',False))


def subset(sample,schema):
    l.c.check(sample['format']=='PYCSON39')
    p=SETS['pink']
    rows,exits,bids,known=l.unpack(sample,schema)
    keys={(n.rsplit(' (',1)[0],l.struct.pack('>f',float(w)))
          for _,n,w,*_ in sample['frame']['d'].values() if n in p['inputs']}
    items=[r for r in rows if r.key in keys]
    active={r.group for r in items}
    return items,{g:v for g,v in exits.items() if g in active}, {
        n:bids.get(n,[])[:5] for n in p['outputs']},sum(len(known.get(n,[]))>=3 for n in p['outputs'])


def actual(sample,schema):
    items,exits,book,known=subset(sample,schema)
    # The first solution is the raw net winner with enough observed orders.
    # The second includes floor, concentration and rank-two profit constraints.
    raw=l.solve(items,exits,book,3)
    gate=l.solve(items,exits,book,3,True)
    result=dict(available=sorted(exits),items=len(items),known_three=known,
                coverage=[sum(len(q)>=k for q in book.values()) for k in range(1,6)],
                raw3=raw and raw['score'])
    if not gate:
        return result
    losses={n:weight*l.c.SELL*(prices[0]-prices[2]) for n,(weight,prices) in gate['depth'].items()}
    l.c.check(abs(sum(losses.values())-gate['net'][0]+gate['net'][2])<1e-5)
    result.update(net=gate['net'],score=gate['score'],cost=gate['cost'],mix=gate['mix'],
                  weighted_drop=losses,depth=gate['depth'],peak=gate['peak'],floor=gate['floor'])
    for tag,k,d in [('one_free',1,1.),('two_half',2,.5),('two_free',2,1.)]:
        win=l.solve(items,exits,book,3,True,k,d)
        result[tag]=dict(score=win['score'],net=win['net'],mix=win['mix'])
    # For one item the free case establishes impossibility if still negative.
    # For two items solve the least uniform discount for the joint margin.
    if result['two_free']['score']>=0. and gate['score']<0.:
        d=1.
        for _ in range(24):
            if abs(win['score'])<=1e-6:
                break
            l.c.check(win['score']>0. and win['eligible']>0.)
            lo,hi=0.,d
            for _ in range(48):
                mid=(lo+hi)/2
                if l.ro.cost(win['ask']-mid*win['eligible'],0.)>win['cost']+win['score']:
                    lo=mid
                else:
                    hi=mid
            d=hi
            win=l.solve(items,exits,book,3,True,2,d)
        l.c.check(abs(win['score'])<=1e-6)
        result['boundary']=dict(discount=d,cap=win['eligible']*(1.-d),mix=win['mix'],net=win['net'][:3])
    return result


def depth(folder,path):
    with zipfile.ZipFile(folder/'PYCSON_313_replay.zip') as z:
        schema=json.loads(z.read('PYCSON_313_replay/app/schema.json'))
    for i,sample in enumerate(json.loads(path.read_text(encoding='utf-8-sig'))['samples']):
        yield dict(round=i+1,value=actual(sample,schema))


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('folder',type=Path)
    ap.add_argument('st39',type=Path)
    ap.add_argument('output',type=Path)
    args=ap.parse_args()
    data={'panels':list(panels(args.folder)),'depth39':list(depth(args.folder,args.st39))}
    args.output.write_text(json.dumps(data,ensure_ascii=False,allow_nan=False,indent=2)+'\n',encoding='utf8')
