"""Upper screen for independent ten-item families. No synthetic orders."""
from pathlib import Path
from time import perf_counter
import argparse
import costscreen as cs
import independent as ind
import reviewloop as review


def scan(rows,ex,book,floor=-.50,excluded=ind.EXCLUDE):
    rows={g:seq for g,seq in rows.items() if g not in excluded}
    ex={g:v for g,v in ex.items() if g in rows}
    pool=dict(cs.prices(rows,'pooled_bound'))
    # Charge one fixed fee pair. Removing per-site minimums gives an upper
    # bound on the net for any choice of actual venues. Keep groups up to 10.
    windows=sorted(cs.envelopes(pool,ex,book,cs.CARD,max_per=10,target=floor),
                   key=lambda w:-w['cap'])
    if not windows:
        raise ValueError('uncovered market')
    ceiling=floor
    witness=None
    checked=0
    for w in windows:
        if w['cap']<ceiling:
            break
        candidate=cs.resolve(rows,pool,book,w,cs.CARD)
        checked+=1
        if candidate is None:
            continue
        ceiling=max(ceiling,candidate['relaxed'])
        if not witness or candidate['first_scenario']>witness['first_scenario']:
            witness=candidate
    upper=min(windows[0]['cap'],ceiling+1e-5)
    if witness and witness['first_scenario']>upper+1e-6:
        raise ArithmeticError('bound error')
    return dict(assets=sum(map(len,rows.values())),groups=len(rows),bands=len(windows),
                checked=checked,upper=upper,witness=witness,
                decision='eliminated' if upper<0 else 'verify_sites_and_depth')


def run(folder,code):
    keys=review.binding(folder,code)
    results={}
    for g in review.GROUPS:
        start=perf_counter()
        data=cs.load(folder,code,g)
        v=scan(*data)
        results[g]=v
        print(code,g,v['bands'],v['checked'],round(v['upper'],5),
              v['witness'] and v['witness']['mix'],round(perf_counter()-start,2),flush=True)
    if review.binding(folder,code)!=keys:
        raise RuntimeError('source changed')
    return results


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('folder',type=Path)
    ap.add_argument('output',type=Path)
    ap.add_argument('--code',choices=list('ABCD'),required=True)
    a=ap.parse_args()
    if a.output.suffix!='.json':
        ap.error('separate JSON output required')
    review.write_json(a.output,run(a.folder,a.code))
