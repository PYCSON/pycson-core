"""Lock a target outcome set, never import prices or stock from another snapshot."""
import argparse
from pathlib import Path
import independent as ind

l=ind.l
CARD=ind.cs.CARD
RATIO={'Danger Zone':4,'Gallery':6}
TARGET=('StatTrak™ AK-47 | Asiimov (Well-Worn)','StatTrak™ AWP | Neo-Noir (Field-Tested)',
        'StatTrak™ Glock-18 | Gold Toof (Well-Worn)','StatTrak™ M4A1-S | Vaporwave (Field-Tested)')


def compare(data,ratio=RATIO,targets=TARGET):
    a,e,b=data
    if set(ratio) & set(ind.EXCLUDE):
        raise ValueError('dependent series')
    if any(len(b.get(n,[]))<3 for n in targets):
        return {'status':'incomplete_depth'}
    book={n:b[n] for n in targets}
    result={}
    for name,count in [('posted',0),('two_at_80pct',2)]:
        z=l.solve(a,e,book,k=3,allocation=ratio,basis=CARD,max_per=10,
                  coupons=count,fraction=.2,detail=True)
        if z is None:
            return {'status':'infeasible'}
        weights=z['depth']
        if set(weights)!=set(targets) or z['mix']!=ratio:
            raise ArithmeticError('route mismatch')
        drop={t:w*(v[0]-v[2])*CARD.sell for t,(w,v) in weights.items()}
        if abs(sum(drop.values())-z['net'][0]+z['net'][2])>ind.TOL:
            raise ArithmeticError('loss reconciliation')
        result[name]=dict(ranks=z['net'][:3],ask=z['ask']-.2*z['eligible'],
                          mix=z['mix'],inputs=z['inputs'],mean=z['mean'])
        if count:
            dynamic=ind.pick(data,slots=count,discount=.2)
            if dynamic['score']+ind.TOL<z['net'][2]:
                raise ArithmeticError('unrestricted search missed route')
            result['dynamic_two']=dict(ranks=dynamic['net'][:3],mix=dynamic['mix'])
    return dict(status='priced',book={t:v[:3] for t,v in book.items()},loss=drop,**result)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('reports',nargs='+',type=Path)
    args=p.parse_args()
    if args.out.suffix!='.json' or args.out.resolve() in {a.resolve() for a in args.reports}:
        p.error('separate output required')
    results=[compare(data) for kind,data,_ in ind.panels(args.folder,args.reports) if kind=='PYCSON39']
    ind.reviewloop.write_json(args.out,results)
