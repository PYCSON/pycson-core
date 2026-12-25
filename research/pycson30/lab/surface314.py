"""Screen every supplied output band. One public bid is an upper bound only.
Never promote even a feasible top-of-book basket to third-order evidence.
"""
from collections import defaultdict, Counter
from pathlib import Path
from bisect import bisect_right
import argparse
import gzip
import json
import struct
import zipfile

import numpy as np
import allbands314 as ab
import core314 as c

BLOCK = ab.EXCLUDE[0]
SLOPES = np.unique(np.r_[-ab.T[:47],ab.T])
MODES = ('W','Market','both')
FLOOR = 12.


def read(z,v,code,group,*,verify_panel=False):
    stem='PYCSON_'+v+'_replay/'
    schema=json.loads(ab.read_member(z,stem+'app/schema.json'))
    tier,variant=group.split('_')
    prefix='StatTrak™ ' if variant=='ST' else ''
    inputs={prefix+name:(col,a,b) for t,col,ins,_ in schema if t==tier
            for name,a,b in ins}
    outs={col:[(prefix+n,ab.Fraction(str(a)),ab.Fraction(str(b))) for n,a,b in items]
          for t,col,_,items in schema if t==tier}
    info=json.loads(ab.read_member(z,stem+'lab/pair312'+code+'.gz'))
    book=info['top']
    if verify_panel:
        if (not book or any(type(x) is not int or x<=0 for x in book.values())
                or sum(len(ins) for t,_,ins,_ in schema if t==tier)!=len(inputs)):
            raise ValueError('invalid panel schema or top quotes')
        seen=set()
    rows=defaultdict(dict)
    with z.open(stem+'lab/'+code+'312_'+group+'.gz') as f,gzip.GzipFile(fileobj=f) as h:
        for j,line in enumerate(h):
            if j>=600000 or len(line)>512:
                raise ValueError('oversized panel')
            identity,name,raw,p,q,r=line.decode().strip().split('\t')
            if verify_panel:
                if (not identity or identity in seen or int(p)<0 or int(q)<0
                        or not 0<=float(r)<=100):
                    raise ValueError('invalid or repeated offer')
                seen.add(identity)
            base=name.rsplit(' (',1)[0]
            col,a,b=inputs[base]
            if col==BLOCK:
                continue
            w=(float(raw)*100-a)/(b-a)
            if not -1e-6<=w<=1+1e-6:
                raise ValueError('wear range')
            key=(base,struct.pack('>f',float(raw)))
            asks=[int(p),int(q) if float(r)>=90 else 0]
            if not any(asks):
                continue
            item=rows[col].setdefault(key,[np.inf,np.inf,min(max(w,0.),1.),name])
            for site,price in enumerate(asks):
                if price>0:
                    item[site]=min(item[site],price/1000)
    if verify_panel and len(seen)!=info['groups'][group]['assets']:
        raise ValueError('partial panel')
    return {col:list(group.values()) for col,group in rows.items()}, {g:outs[g] for g in rows},book


def outputs_at(outputs,book,mean):
    data={}
    for col,items in outputs.items():
        names=[n+' ('+ab.GRADES[bisect_right(ab.CUTS,a+mean*(b-a))]+')' for n,a,b in items]
        prices=[book.get(n,0)/1000 for n in names]
        if prices and min(prices)>0:
            data[col]=(sum(prices)*c.SELL/(10*len(prices)),min(prices)*.9506*.98,names,prices)
    return data


def shortlist(p,w,limit=6):
    # For nonnegative and nonpositive slopes retain the union of two
    # limit-deep frontiers. Each physical signature occurs once in this mode.
    from bisect import insort
    low,high,keep=[],[],[]
    for i in np.argsort(p,kind='stable'):
        if not np.isfinite(p[i]):
            break
        if len(low)==limit and low[-1]<=w[i] and high[-1]<=-w[i]:
            continue
        keep.append(i)
        for bucket,value in ((low,w[i]),(high,-w[i])):
            insort(bucket,value)
            if len(bucket)>limit:
                bucket.pop()
    return keep


def curves(rows):
    p,q,w=np.asarray([x[:3] for x in rows]).T
    blocks=[]
    for price in (p,q,np.minimum(p,q)):
        keys=shortlist(price,w)
        a=c.BUY*price[keys]+SLOPES[:,None]*w[keys]
        if len(keys)<6:
            a=np.pad(a,((0,0),(0,6-len(keys))),constant_values=np.inf)
        blocks.append(np.partition(a,5,axis=1)[:,:6])
    return np.stack(blocks)


def bound(data,costs,lo,hi,floor=FLOOR,exclude=()):
    groups=[k for k,v in data.items() if k not in exclude and v[1]>=floor-1e-8]
    if len(groups)<2:
        return []
    offset=10*np.where(SLOPES>=0,float(hi),float(lo))*SLOPES-.99
    table=np.concatenate([data[k][0]-costs[k] for k in groups],axis=-1)
    top=np.partition(table,-10,axis=-1)[:,:,-10:].sum(axis=-1)
    z=top+offset[None,:]-np.array([[1],[1],[2]])*c.SITE
    ans=[]
    for j,mode in enumerate(MODES):
        i=int(np.argmin(z[j]))
        if np.isfinite(z[j,i]):
            ans.append((float(z[j,i])+1e-5,mode,float(SLOPES[i])))
    return ans


def screen(rows,outputs,book,extra=False):
    costs={k:curves(g) for k,g in rows.items()}
    types={'strict':(FLOOR,()),'without_prisma2':(FLOOR,ab.EXCLUDE[1:]),'lower_floor_diagnostic':(0,())}
    records=defaultdict(list)
    spans=ab.bands(outputs)
    for a,b in spans:
        data=outputs_at(outputs,book,(a+b)/2)
        for tag,(floor,exclude) in types.items():
            for cap,mode,t in bound(data,costs,a,b,floor,exclude):
                records[tag].append((cap,mode,t,a,b))
    result=dict(signatures=sum(len(x) for x in rows.values()),series=len(rows),intervals=len(spans))
    for tag,vals in records.items():
        val,mode,t,a,b=max(vals)
        result[tag]=dict(upper=val,mode=mode,lo=float(a),hi=float(b),
                         surviving=sum(x[0]>=-1 for x in vals),
                         by_source={m:max((x[0] for x in vals if x[1]==m),default=None) for m in MODES})
    return (result,records) if extra else result


def main():
    ap=argparse.ArgumentParser()
    for x in ('old312','old313','out'):
        ap.add_argument(x,type=Path)
    ap.add_argument('--codes',default='DABC')
    ap.add_argument('--groups',nargs='+',default=ab.GROUPS)
    args=ap.parse_args()
    answer={}
    for code in args.codes:
        v='313' if code=='D' else '312'
        with zipfile.ZipFile(args.old313 if code=='D' else args.old312) as z:
            answer[code]={}
            for group in args.groups:
                res=screen(*read(z,v,code,group))
                answer[code][group]=res
                print(code,group,res['signatures'],*[round(res[k]['upper'],4) if k in res else None
                      for k in ['strict','without_prisma2','lower_floor_diagnostic']],flush=True)
                args.out.write_text(json.dumps(answer,indent=2,allow_nan=False)+'\n',encoding='utf8')


if __name__=='__main__':
    main()
