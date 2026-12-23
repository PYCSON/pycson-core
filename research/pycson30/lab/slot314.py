"""Cross-time counterfactuals. A snapshot plus ONE extra quote, no inventory pooling."""
import argparse
import json
import math
import struct
from full_depth314 import panel
import core314 as c
import price314 as px

def evaluate(src,book,sig,mode,cache,full,wear,second_wear):
    quotes={k:[round(p*1000) for p in v] for k,v in book.items() if mode=='six' or k[0] not in 'KH'}
    # Preserve replay asset identities within a panel, prefix keys with the collection.
    # Round cost and normalized wear up. Do not export individual references.
    raw=[(s+':'+i,v,round(p*1e6),math.ceil(w*1e9)) for s,i,v,p,w in src]
    funds={}
    scenarios=[('F',.451,'X'),('F',.50,'X'),('F',.55,'X'),('F',.60,'X'),
            ('F',wear,'X'),('F',wear,'W'),('F',.625,'X'),
            ('M',.16,'X'),('M',second_wear,'X'),('Z',.16,'X'),('A',.16,'X')]
    for code,w,venue in scenarios:
        if not full and not (code=='F' and (w==.451 or w==wear)):continue
        base=c.NAMES[code].rsplit(' (',1)[0]
        blocked={code+':'+i for i,(n,y) in sig.items()
                 if n.rsplit(' (',1)[0]==base and struct.pack('>f',y)==struct.pack('>f',w)}
        pool=c.pool(x for x in raw if x[0] not in blocked)
        by_series={s:[g for k,g in pool.items() if k[0]==s] for s in c.NAMES}
        reduced=[r for groups in by_series.values() for g in c.skim(groups) for r in g.values()]
        result=px.best_price(reduced,quotes,code,w,venue,cache=cache)
        result['removed_signatures']=len(blocked)
        result['matched_wax_usd']=[p/1e6 for k,v,p,w0 in raw if k in blocked and v=='W']
        plan=result.pop('plan')
        if plan:
            result.update(mix=plan['mix'],mean=plan['mean'],cost=plan['cost'],net=plan['net'],share=plan['peak'])
        funds[f'{code}_{w:.6f}_{venue}']=result
    return funds


def main():
    a=argparse.ArgumentParser()
    a.add_argument('archive312');a.add_argument('archive313');a.add_argument('--codes',default='ABCD')
    a.add_argument('--wear',type=float,required=True)
    a.add_argument('--mp9',type=float,required=True)
    args=a.parse_args()
    results={}
    for code in args.codes:
        args_panel=(args.archive313,'313') if code=='D' else (args.archive312,'312')
        snap=panel(*args_panel,code)
        cache={}
        results[code]={mode:evaluate(*snap,mode,cache,code=='B',args.wear,args.mp9) for mode in ('four','six')}
    print(json.dumps(results,indent=2))


if __name__=='__main__':main()
