"""Replay generated cases using the production panel and local HTTP handler."""
from pathlib import Path
from contextlib import redirect_stdout
from io import StringIO
import json,ready_writer,follow

CASES='qty0 qty1 qty2 qty3 qty0wear qty0swap qty0tie qty0lower qty0spare qty0fee qty0buyer qty0stale qty0price qty0cache'.split()

def collect(writer,k):
    path=Path(__file__).resolve().parents[2]/'observer'/'fixtures'/writer/'journal316.py'
    with redirect_stdout(StringIO()):
        d,n=ready_writer.run(path,'cut_prefix_'+k)
    assert follow.present(d) and not d['execution_verified'] and not d['confirmed_furnaces'] and d['ev_usd'] is None
    chain=d.get('follow',{})
    plan=d.get('first_decision',{}).get('pressure_example',{})
    z=d.get('quantity_check')
    if z:
        assert not any(t in json.dumps(z) for t in ('"user"','"oid"','"profile"','"fen"','"price"'))
    return dict(pages=n,field_stage=chain.get('field_chain_stage',False),stop=d.get('stop_reason') or chain.get('stop_reason'),CD=chain.get('exit_rechecks',0),
                paired=d['paired_windows'],locked_mills=plan.get('face_mills'),stress=plan.get('pressure_stress_234_usd'),
                check=z)

def report():
    a,b=[{k:collect(w,k) for k in CASES} for w in ('legacy317','base327')]
    assert a==b
    return dict(synthetic=True,real_windows=0,cases=a,pages=sum(x['pages'] for x in a.values()))

if __name__=='__main__':print(json.dumps(report(),indent=2,sort_keys=True))
