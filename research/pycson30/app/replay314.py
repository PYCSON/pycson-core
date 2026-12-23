"""Recompute one frozen six-collection route only. Local, no secrets or network."""
from pathlib import Path
from json import loads
from core314 import SELL, full_cost, assess, EXITS, check


def reproduce(record):
    items=record['items']
    lookup={n+' (Field-Tested)':s+str(i) for s,names in EXITS.items() for i,n in enumerate(names)}
    raw={lookup[n]:[top] for n,_,top,_ in record['exit']}
    hybrid={lookup[n]:[min(top,old) if old is not None else top] for n,_,top,old in record['exit']}
    check(len(raw)==len(hybrid)==12)
    for book, column in [(raw,'ev'),(hybrid,'blend')]:
        v=assess(items,book)
        check(abs(v['cost']-record['cost'])<1e-7)
        check(abs(v['net'][0]-record[column])<1e-7)
        check(v['net'][2] is None and not v['pass_model'])
    return record['cost'],record['ev'],record['blend']


if __name__=='__main__':
    file=Path(__file__).with_name('case314.json')
    if not file.exists():
        raise SystemExit('Place the private case314.json from the Windows package beside this script.')
    cases=loads(file.read_text(encoding='utf-8'))
    print('Panel   full cost   paired top EV   mixed historical EV    live third')
    for code,row in cases.items():
        total,best,blend=reproduce(row)
        print(f'{code:6} {total:10.5f} {best:15.5f} {blend:21.5f}       UNKNOWN')
