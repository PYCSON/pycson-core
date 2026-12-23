"""Offline latency comparison. All transport responses are mocked, including optional history."""
from collections import defaultdict
from pathlib import Path
import argparse
import json
import statistics
import time

import core314 as c
import observe314 as o
from test_speed314 import Tape


def history(path):
    """Replay selected prices from one old ordinary run. Never reconstruct real IDs."""
    if path.stat().st_size>30_000_000:
        raise ValueError('size')
    a=json.loads(path.read_text(encoding='utf-8-sig'))
    c.check(a['format']=='PYCSON37_WATCH' and a['mode']=='Cla_Normal')
    d=a['samples'][0]
    code_by_name={name:s for s,name in c.LOOKUP.items()}
    groups=defaultdict(list)
    for row in d['frame']['d'].values():
        p,n,w=row[:3]
        if n in code_by_name:
            s=code_by_name[n]
            o.skin(s,float(w))
            c.check(type(p) is int and 0<p<10**9)
            groups[s].append((p,float(w)))
    t=Tape(per=0,orders=0)
    cache={}
    for s,n in c.LOOKUP.items():
        for j,(p,w) in enumerate(sorted(groups[s])):
            i=10**17+len(t.first)
            t.first.append(dict(item_id=str(i),name=n,price=p,float=w,
                                paint_index=o.PAINT[s],delivery='regular'))
            if j<50:
                t.groups[n]['listings'].append(dict(name=n,item_id=i))
            else:
                cache[str(i)]=dict(name=n,code=s,w=w,paint=o.PAINT[s],seed=None,s=o.skin(s,w))
    c.check(len(t.first)<=900)
    t.second=list(t.first)
    for n in c.BOOKS:
        book=d['books'].get(n,{})
        # Quote ladder only. Historical buyer diversity is not recoverable here.
        prices=sorted([x['price'] for category in ('orders','unknown_quotes')
                       for x in book.get(category,()) if x['filters'] is None and x['remaining']>0],
                      reverse=True)[:3]
        for p in prices:
            t.orders.append(dict(id=len(t.orders)+1,name=n,game='csgo',amount=1,
                                 filled=0,price=p,filters=None,by=None))
    return t,cache


def compare(t):
    slow=t.run(False)
    fast=t.run(True)
    for key in ('offers','bids','distinct','counts','analysis','seen','probe'):
        if slow[key]!=fast[key]:
            raise ValueError('path mismatch: '+key)
    return slow,fast


def display(r):
    b=r['analysis']
    m=r['timing']
    best=b.get('best')
    net='unknown' if not best else format(best['net'][2],'+.4f')
    print(m['mode'], 'items', b.get('unique'), 'mixes',b.get('covered'),
          'requests',sum(m['requests'].values()), 'simulated_s',m['ms']['to_result']/1000,
          'third_EV_USD',net)


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--history',type=Path,help='Optional private 3.7 Cla_Normal JSON, first observation only')
    args=p.parse_args()
    print('OFFLINE. Synthetic order identities, 0.5 s per mock response. No live price inference.')
    for n in (4,12,20):
        print('Synthetic example, buy pages per pass',n//8+1)
        for r in compare(Tape(per=5,orders=n)):
            display(r)
    if args.history:
        t,previous=history(args.history)
        print('Historical prices, simulated visibility, up to 50 per name')
        for r in compare(t):
            display(r)
        print('Conditional on all extra historical IDs being known and visible twice')
        display(t.run(cache=previous))
        samples=[]
        for _ in range(21):
            start=time.perf_counter()
            t.run()
            samples.append(time.perf_counter()-start)
        print('Host median for 21 repeats excluding simulated waits, ms',round(statistics.median(samples)*1000,3))


if __name__=='__main__':
    main()
