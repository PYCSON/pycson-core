"""Release check against the frozen 24 Dec evidence. No fresh collection.
Fast by default; --reference is for changes to pricing, pruning or selection.
"""
import argparse
from collections import defaultdict
import json
from pathlib import Path
from time import perf_counter

import reviewdepth
import reviewloop as loop

REF = Path(__file__).resolve().parents[1]/'milestones/2026-12-24-cost-audit/aggregate.json'
SCENARIOS = ('base','one20','two20','target20')


def require(ok, message):
    if not ok:
        raise ArithmeticError(message)


def validate(panel, fast, old, reference=None):
    """Compare decisions. Independent ceilings need not be numerically identical."""
    require(panel['panel']=='D' and set(panel['tiers'])==set(loop.GROUPS),'wrong panel')
    for g,v in panel['tiers'].items():
        before=old['pooled_D_necessary_only'][g]['pooled_bound']
        require((v['windows'],v['over_one'])==(before['windows'],before['verify']),
                'scope or ceiling drift')
        require(v['first_upper']<1 and not before['candidates'],'single gate drift')
    require(panel['batch']['verdict']['action']==old['batch_limit']['action'],'batch gate drift')
    expected=old['audit']['actual']
    grouped=defaultdict(list)
    for i,row in enumerate(fast):
        grouped[row['series']].append(i)
    require(set(grouped)==set(expected) and all(len(ix)==len(expected[g]) for g,ix in grouped.items()),
            'frozen depth evidence incomplete')
    if reference is not None:
        require(len(fast)==len(reference),'size mismatch')
    for g,indices in grouped.items():
        old_values=sorted(x['card_reference'] for x in expected[g])
        caps=[fast[i]['base']['cap'] for i in indices]
        require(all(v is not None for v in caps) and
                all(u+loop.TOL>=v for u,v in zip(sorted(caps),old_values)), 'cap below archive')
        if reference is not None:
            scores=sorted(reference[i]['base']['score'] for i in indices)
            require(all(abs(u-v)<loop.TOL for u,v in zip(scores,old_values)), 'old optimum drift')
    if reference is not None:
        for a,b in zip(fast,reference):
            require(a['series']==b['series'],'different sample order')
            for mode in SCENARIOS:
                x,y=a[mode],b[mode]
                require(x['action']==y['action'] and x['cap']==y['cap'],'decision drift')
                if x['action']=='stop_by_bound':
                    require(y['checked'] and (y['score'] is None or y['score']<0),'missed positive')
                else:
                    require(x['score']==y['score'],'optimum drift')


def run(folder,reports,cache,reference=False):
    old=json.loads(REF.read_text(encoding='utf8'))
    panel=loop.run(folder,'D',cache)
    start=perf_counter()
    quick=reviewdepth.replay(folder,reports)
    seconds=perf_counter()-start
    slow=None
    exact=None
    if reference:
        start=perf_counter()
        exact=reviewdepth.replay(folder,reports,True)
        slow=perf_counter()-start
    validate(panel,quick,old,exact)
    return dict(status='reference_checked' if reference else 'scope_and_bounds_checked',
                panel=panel,depth=exact if reference else quick,
                quick_seconds=seconds,reference_seconds=slow,
                next_step='hold_frozen_inputs',market_actions=False)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('reports',type=Path,nargs='+')
    p.add_argument('--cache',type=Path)
    p.add_argument('--reference',action='store_true')
    args=p.parse_args()
    if args.out.resolve() in [path.resolve() for path in args.reports] or args.out.suffix!='.json':
        p.error('choose a separate output JSON')
    try:
        data=run(args.folder,args.reports,args.cache,args.reference)
    except Exception as exc:
        loop.write_json(args.out,dict(status='blocked',market_actions=False,error=type(exc).__name__))
        raise
    loop.write_json(args.out,data)
    print(data['status'], data['next_step'], data['panel']['cache_hits'])
