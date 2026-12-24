"""First-order screens for StatTrak Restricted inputs. Missing depth is never synthesized."""
from pathlib import Path
import argparse
import math
import json
import zipfile
import ladder314 as l
import surface314 as surface

PAIR=('Spectrum','Wildfire')
FOCUS=PAIR+('eSports 2013','Bravo')
SKIP={'Arabesque','Prisma 2'}
c=l.c


def data(folder,code):
    version='313' if code=='D' else '312'
    with zipfile.ZipFile(folder/('PYCSON_'+version+'_replay.zip')) as z:
        rows,ex,b=surface.read(z,version,code,'Res_ST')
    def short(g):
        return g.removeprefix('The ').removesuffix(' Collection')
    rows={short(g):items for g,items in rows.items() if short(g) not in SKIP}
    ex={short(g):[(name,float(a/100),float(b/100)) for name,a,b in z]
        for g,z in ex.items() if short(g) in rows}
    names={n+' ('+grade+')' for items in ex.values() for n,_,_ in items for grade in l.ro.GRADES}
    priced={n:[b[n]/1000] for n in names if b.get(n,0)>0}
    book={n:q for n,q in priced.items() if q[0]*.9506*.98>=12}
    return rows,ex,book,dict(series=len(rows),records=sum(map(len,rows.values())),
      inputs=len({v[3] for group in rows.values() for v in group}),priced=len(priced),floor=len(book),
      windows=sum(1 for _ in l.windows(ex,book,1,False)))


def split(rows,scope):
    w,m,pooled=[],[],[]
    for g in scope:
        for i,(a,b,wear,name) in enumerate(rows[g]):
            if math.isfinite(a):
                w.append(l.ro.Row(g,(name,i,'W'),a,wear))
            if math.isfinite(b):
                m.append(l.ro.Row(g,(name,i,'Market'),b,wear))
            pooled.append(l.ro.Row(g,(name,i),min(a,b),wear))
    return w,m,pooled


def bounds(pools,ex,book,count=0,frac=0.):
    # The cheapest per-signature merged list relaxes a mixed basket. The second
    # activation fee is unavoidable. Ignore residuals for each upper bound.
    return {mode:l.rank_windows(pool,ex,book,1,False,count,frac)[0][0]-int(mode=='mixed')*c.SITE
            for mode,pool in zip(('W','Market','mixed'),pools)}


def base(pools,ex,book,allocation=None):
    w,m,pooled=pools
    cap=bounds(pools,ex,book)
    win=None
    for site,items in [('W',w),('Market',m),('mixed',w+m)]:
        if win and cap[site]<win['score']-1.e-6:
            continue
        pick=l.solve(items,ex,book,1,mixed=site=='mixed',allocation=allocation,detail=True)
        if pick:
            c.check(pick['score']<=cap[site]+1.e-5)
            if not win or pick['score']>win['score']:
                win=dict(pick,venue=site)
    if win:
        win['caps']=cap
    return win


def first_threshold(pool,ex,book,count):
    """Invert the full one-venue cost of actual observed inputs and re-solve.
    A first-rank value of +1 is necessary to pass rank 2, never sufficient.
    """
    d=.75
    for _ in range(14):
        win=l.solve(pool,ex,book,1,False,count,d,detail=True)
        if win is None or win['score']<1.-1e-6:
            return None
        if abs(win['score']-1.)<1.e-6:
            return dict(discount=d,pair_cap=win['eligible']*(1.-d),winner=win)
        hi,lo=d,0.
        for _ in range(50):
            mid=(lo+hi)/2
            if l.ro.cost(win['ask']-win['eligible']*mid,0.)>win['cost']+win['score']-1.:
                lo=mid
            else:
                hi=mid
        d=hi
    raise ArithmeticError('root not converged')


def reserve(rows,ex,book):
    # Only grade eligibility is stressed. All receipts still use rank one.
    pools=split(rows,PAIR)
    result={}
    for gap in (.05,.10):
        eligible={n:q for n,q in book.items() if q[0]*(1.-gap)*.9506*.98>=12}
        result[str(gap)]=base(pools,{g:ex[g] for g in PAIR},eligible)
    return result


def check(folder,code):
    rows,ex,book,out=data(folder,code)
    sub=lambda groups:{g:ex[g] for g in groups}
    all_pools=split(rows,ex)
    out['baseline']=base(all_pools,ex,book)
    out['reserve']=reserve(rows,ex,book)
    print(code,'baseline',out['baseline']['score'],out['baseline']['mix'],flush=True)
    rest=[g for g in ex if g not in PAIR]
    out['neither_ceiling']=bounds(split(rows,rest),sub(rest),book)
    pair=split(rows,PAIR)
    out['counts']={str(k):base(pair,sub(PAIR),book,{PAIR[0]:k,PAIR[1]:10-k}) for k in (4,5,6)}
    out['upper']={name:bounds(all_pools,ex,book,n,d) for name,n,d in
                  [('one_63',1,.63),('two_50',2,.5),('two_53',2,.53)]}
    out['pair']={name:l.solve(pair[0],sub(PAIR),book,1,False,n,d,detail=True) for name,n,d in
                 [('one_half',1,.5),('two_half',2,.5),('one_free',1,1.)]}
    out['pair_caps']={name:bounds(pair,sub(PAIR),book,n,d) for name,n,d in
                      [('one_free',1,1.),('two_half',2,.5)]}
    print(code,'upper',out['upper'],flush=True)
    focus=split(rows,FOCUS)[0]
    out['cases']={name:l.solve(focus,sub(FOCUS),book,1,False,n,d,detail=True) for name,n,d in
                  [('two_50',2,.5),('one_65',1,.65),('two_60',2,.6)]}
    out['threshold']={str(n):first_threshold(focus,sub(FOCUS),book,n) for n in (1,2)}
    print(code,'threshold',[round(x['discount'],5) for x in out['threshold'].values()],flush=True)
    return out


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('archives',type=Path)
    ap.add_argument('output',type=Path)
    ap.add_argument('--codes',default='ABCD')
    args=ap.parse_args()
    values={}
    for code in args.codes:
        values[code]=check(args.archives,code)
        args.output.write_text(json.dumps(values,ensure_ascii=False,allow_nan=False,indent=2)+'\n',encoding='utf8')
