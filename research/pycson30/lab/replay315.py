"""Rebuild two-venue anonymous replay and time changed listings. No network."""
from functools import lru_cache
from itertools import combinations
from pathlib import Path
from statistics import median
from time import perf_counter
import argparse
import json
import math
import discover315 as ds
import engine315 as e

# Demonstration events. Only the anchor wear and price are simulated.
SCENARIOS={
    'djinn':('W',.411,.412,6.127),
    'xiang':('W',.248,.25,10.122),
    'fowl':('W',.2103,.2104,9.967),
    'spy':('W',.4002,.4004,16.846)
}


@lru_cache(maxsize=2)
def source(root,c,tier):
    return ds.prepare(root,c,tier)


def data(root,code,c):
    rows,ex,b,limits=source(root,c,'Cla_Normal' if code=='spy' else 'Cla_ST')
    profile=e.profile(code)
    ls=[]
    for n,(g,a,y) in profile['inputs'].items():
        if (a,y)!=limits[n.rsplit(' (',1)[0]]:raise ArithmeticError('input range')
        outputs={(s,j,k) for s,j,k in ex[g]}
        configured={(s.rsplit(' (',1)[0],j,k) for s,(group,j,k,_) in profile['outputs'].items() if group==g}
        if configured!=outputs:raise ArithmeticError('output coverage '+g)
        for u,v,w,m in rows.get(g,[]):
            if m==n:
                for site,price in [('W',u),('Market',v)]:
                    if price<math.inf:ls.append([m,site,a+(y-a)*w,price])
    return dict(format='check315',kind='archive',code=code,rows=ls,
                book={n:b.get(n,[]) for n in profile['outputs']},known={},extra=0.)


def measure(r):
    if not r['q1']:return None
    z=r['q1']
    return dict(net=z['net'][0],mix=z['mix'],cost=z['cost'],mean=z['mean'],
                certified=r['certified'],cap=z['caps'].get('first_one'))


def actual_pairs(engine,book):
    # Scenario: keep the physical wear AND use each item's own price.
    # Never discount an unbounded reference quote or reuse a physical item.
    assets=engine.opts['both',engine.core]
    summary={}
    for count in [1,2]:
        candidates=list(combinations(assets,count))
        timing=[]
        top={}
        inconclusive=0
        for pair in candidates:
            start=perf_counter()
            r=engine.quote(book,[x.export() for x in pair])
            timing.append((perf_counter()-start)*1e3)
            m=measure(r)
            if not m:continue
            if not m['certified']:inconclusive+=1
            for pct in [20,25,30]:
                # Use a constant slope only when no clipped minimum can change.
                cut=[(x.price*(100-pct)+99)//100 for x in pair]
                if min(cut)<5000:
                    alt=measure(engine.quote(book,[[x.skin,x.site,x.raw,v/1000] for x,v in zip(pair,cut)]))
                    value=alt['net']
                else:
                    value=m['net']+e.BUY*sum(x.price-v for x,v in zip(pair,cut))/1000
                if pct not in top or top[pct]['q1']<value:
                    # Re-enter best event at its rounded, discounted price.
                    alt=engine.quote(book,[[x.skin,x.site,x.raw,v/1000] for x,v in zip(pair,cut)])
                    if abs(value-alt['q1']['net'][0])>1e-6:raise ArithmeticError('discount')
                    z=alt['q1']
                    legs=e.weight(engine.p,z['mix'])
                    proceeds=sum(w*book[n][0] for n,w in legs.items())
                    peak=max(w*book[n][0] for n,w in legs.items())/proceeds
                    top[pct]=dict(q1=value,mix=z['mix'],cost=z['cost'],peak=peak,first_gross=proceeds,
                                  raw_total=sum(x.price for x in pair)/1000,cut_total=sum(cut)/1000,
                                  fraction_to_q2=(value-1)/(proceeds*e.SELL),
                                  fraction_to_q3=value/(proceeds*e.SELL))
        summary[count]=dict(events=len(timing),uncertain=inconclusive,top=top,
                            median_ms=median(timing),p95_ms=sorted(timing)[math.ceil(.95*len(timing))-1])
    return summary


def run(root,folder,output):
    totals={}
    folder.mkdir(exist_ok=True,parents=True)
    for code,(site,w,q,price) in SCENARIOS.items():
        current={}
        for c in 'ABCD':
            d=data(root,code,c)
            book=d['book']
            start=perf_counter()
            en=e.Engine(code,d['rows'])
            r=en.quote(book)
            cold=(perf_counter()-start)*1000
            lock=[[en.core,site,a,price] for a in (w,q)]
            event=en.quote(book,lock)
            current[c]=dict(raw=len(d['rows']),unique=en.unique,base=measure(r),scenario=measure(event))
            if c!='D':continue
            (folder/(code+'.json')).write_text(json.dumps(d,ensure_ascii=False),encoding='utf-8')
            inv=en.inverse(book,[w,q],site)
            current[c].update(fixed=measure(e.Engine(code,d['rows'],False).quote(book)),
                              cold_ms=cold,caps={k:r['cap'] for k,r in inv.items()},
                              observed=actual_pairs(en,book))
            print(code,round(cold,2),current[c]['base']['net'],current[c]['scenario']['net'],
                  [round(v['q1'],4) for v in current[c]['observed'][2]['top'].values()],flush=True)
        totals[code]=current
        output.write_text(json.dumps(totals,ensure_ascii=False,allow_nan=False,indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('output',type=Path)
    a=p.parse_args()
    run(a.root,a.folder,a.output)
