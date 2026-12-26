"""Release gate. Use private local inputs only, report aggregate facts only."""
import argparse
import json
from pathlib import Path
import discover315 as ds
import mixed315
import engine315 as e


def enforce(ok,reason):
    if not ok:raise ArithmeticError(reason)


def review(root,screen,bench,reports):
    panels=list(ds.nf.ind.panels(root,reports))
    coverage={code:max(sum(len(b.get(name,[]))>=3 for name in e.profile(code)['outputs'])
                       for _,(_,_,b),_ in panels) for code in e.SPECS}
    enforce(len(panels)==20,'new depth panel, re-evaluate coverage')
    enforce(all(coverage[k]==0 for k in ('fowl','djinn','xiang')),'inspect fresh depth')
    enforce(set(screen)==set(ds.cs.s.ab.GROUPS),'missing groups')
    blocked=mixed315.case(ds.prepare(root,'D','Cla_Normal'),30,False)
    enforce(blocked['upper']<0 and abs(blocked['top']+.72151)<.0001,'reopen mixed signal')
    first={}
    for slots in [1,2]:
        key=str(slots)+'_0.8'
        vals=[g[key] for g in screen.values()]
        bands=sum(v['bands'] for v in vals)
        ub=max(v['upper'] for v in vals if v['upper'] is not None)
        enforce(bands==872 and ub<1,'new candidate at 20 percent')
        first[slots]=dict(bands=bands,upper=ub)
    enforce(set(bench)==set(e.SPECS),'desktop coverage')
    for code,expected in [('djinn',1.1532),('xiang',2.1719),('fowl',1.8509),('spy',5.298)]:
        r=bench[code]['D']
        pct='20' if code=='spy' else '25' if code=='djinn' else '30'
        enforce(r['base']['net']<0 and r['base']['net']>=r['fixed']['net']-1e-6,'baseline')
        value=r['observed']['2']['top'][pct]['q1']
        enforce(abs(value-expected)<.0001,'pair regression')
    return dict(depth_panels=len(panels),best_depth_coverage=coverage,first=first,
                rejected=blocked,bench=bench)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for key in ('folder','screen','bench','dest'):p.add_argument(key,type=Path)
    p.add_argument('reports',nargs='+',type=Path)
    d=p.parse_args()
    read=lambda path:json.loads(path.read_text(encoding='utf8'))
    result=review(d.folder,read(d.screen),read(d.bench),d.reports)
    if d.dest.suffix!='.json' or d.dest.exists():p.error('use a new output JSON')
    d.dest.write_text(json.dumps(result,allow_nan=False,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
