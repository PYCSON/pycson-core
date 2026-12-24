"""Find minimum uniform discount on two real inputs, re-solving all compatible mixes."""
import argparse
from pathlib import Path
import json, zipfile
import ladder314 as audit


def threshold(sample,schema,prior,omit=()):
    items,exits,bids,_=audit.unpack(sample,schema)
    fraction=1.
    chosen=prior
    if chosen is None or chosen['score']<0.:
        return None
    # Cost is piecewise linear. Invert it for a fixed basket and re-optimize.
    # Each step provides a feasible bound. The final global score must equal zero.
    for step in range(20):
        if abs(chosen['score'])<=1e-6:
            return dict(discount=fraction,steps=step,original_pair=chosen['eligible'],
                        pair_cap=(1-fraction)*chosen['eligible'],mix=chosen['mix'],
                        net=chosen['net'][:3],grades=chosen['grades'],mean=chosen['mean'],
                        floor=chosen['floor'],peak=chosen['peak'],ten_ask=chosen['ask'])
        audit.c.check(chosen['score']>0 and chosen['eligible']>0)
        ceiling=chosen['cost']+chosen['score']
        lo,hi=0.,fraction
        for j in range(48):
            mid=(lo+hi)/2
            if audit.ro.cost(chosen['ask']-mid*chosen['eligible'],0.)>ceiling:
                lo=mid
            else:
                hi=mid
        fraction=hi
        chosen=audit.solve(items,exits,bids,3,True,2,fraction,omit)
    raise ArithmeticError('discount root unresolved')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for key in ('archive','depth','out','normal','st'):
        parser.add_argument(key,type=Path)
    args=parser.parse_args()
    with zipfile.ZipFile(args.archive) as z:
        schema=json.loads(z.read('PYCSON_313_replay/app/schema.json'))
    data={}
    for key,path in [('normal',args.normal),('st',args.st)]:
        samples=json.loads(path.read_text(encoding='utf-8-sig'))['samples']
        data[key]=[]
        for i,sample in enumerate(samples):
            rows=json.loads(args.depth.read_text(encoding='utf8'))[key]
            entry=rows[i+(1 if key=='st' else 0)]
            result={}
            for tag,skip in ([('two_free',()),('independent_free',('Prisma 2',))] if key=='st' else [('two_free',())]):
                x=threshold(sample,schema,entry[tag],skip)
                result[tag]=x
                print(key,i,tag,None if not x else [round(x[n],5) for n in ('discount','steps','original_pair','pair_cap')],flush=True)
            data[key].append(result)
            args.out.write_text(json.dumps(data,indent=2,allow_nan=False)+'\n',encoding='utf8')
