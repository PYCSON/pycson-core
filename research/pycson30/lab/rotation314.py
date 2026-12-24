"""Frozen-book shortlist diagnostics. A, B, C and D are historical asks.
The pricing stress is hypothetical. The client's eight-code presearch is fixed.
"""
import json
import argparse
from pathlib import Path
from collections import Counter
import procure314 as pr
from procure314 import c,br
import profit314
import observe314


def client(rows,names,bids,extra):
    import struct
    codes={name:key for key,name in c.CATALOG.items()}
    inputs=[]
    for group,i,v,p,w in rows:
        wear=struct.unpack('>f',bytes.fromhex(i.rsplit('#',1)[1]))[0]
        tag=observe314.skin(codes[names[i]],wear)
        item=c.offer(tag,wear,v,p)
        if c.series(item[0])!=group or abs(item[-1]/1e9-w)>1e-6:
            raise ArithmeticError('normalization failure')
        inputs.append(item)
    plan=profit314.pick(c.search(inputs,bids,extra))
    if plan is None:
        raise ArithmeticError('no complete client plan')
    return profit314.split(plan)['margin']


def discount(rows,cut):
    return [(s,i,t,p*(1-cut) if t=='Market' else p,w) for s,i,t,p,w in rows]


def run(src,archives,index=-1):
    sample,bids,fx,extra=br.read_round(src,index)
    output={}
    watch=set(c.ROTATE.values())
    hedge=None
    for code in 'ABCD':
        rows,names=pr.history(archives[int(code=='D')],code)
        panel={}
        for label,pool in [('wax',[x for x in rows if x[2]=='W']),('both',rows)]:
            short=pr.limit(pool,names,watch)
            independent=pr.best(short,bids,extra)[0]['margin']
            on_client=client(short,names,sample['bids'],extra)
            panel[label]=dict(quoted=len(short),client=on_client,independent=independent)
        for cut in (.05,.06):
            shifted=discount(rows,cut)
            full,chosen=pr.best(shifted,bids,extra)
            products=Counter(names[i] for s,i,*_ in chosen)
            if hedge is None:
                # Choose on panel A only, then freeze. Also seek the adjacent
                # WW variant of any additional FT skin. No future asks used.
                hedge=watch|set(products)|{c.LOOKUP['K']}
                hedge|={k.replace('(Field-Tested)','(Well-Worn)') for k in set(products)-watch
                        if k.endswith('(Field-Tested)')}
            def score(offers):
                return pr.best(offers,bids,extra)[0]['margin']
            shortlist=pr.limit(shifted,names,hedge)
            panel[str(round(cut*100))]=dict(
                client=client(shortlist,names,sample['bids'],extra),quotes=len(shortlist),
                full=full['margin'],net3=full['net3'],mix=full['mix'],peak=full['peak'],
                sites=full['venues'],products=dict(products),
                no_F=score([x for x in shifted if x[0]!='F']),
                eight=score(pr.limit(shifted,names,watch)),
                expanded=score(shortlist))
        output[code]=panel
    return dict(conditional_only=True,shortlist=sorted(watch),extra_research=sorted(hedge-watch),
                panels=output)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report',type=Path)
    parser.add_argument('history',type=Path,nargs=2)
    parser.add_argument('--index',type=int,default=-1)
    args=parser.parse_args()
    print(json.dumps(run(args.report,args.history,args.index),indent=2,allow_nan=False))
