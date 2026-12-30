"""Entire desktop flow against synthetic data, no remote reads."""
from pathlib import Path
from contextlib import redirect_stdout
from io import StringIO
import json,ready_writer,follow

CASES='keep badfirst badlater edgeUp edgeDown covered early last cheap swap gap late repriced zero wear fee null leader'.split()

def collect(writer,k):
    path=Path(__file__).resolve().parents[2]/'observer'/'fixtures'/writer/'journal316.py'
    with redirect_stdout(StringIO()):
        d,n=ready_writer.run(path,'cut_prefix_standing_'+k)
    assert follow.present(d) and not d['execution_verified'] and not d['confirmed_furnaces'] and d['ev_usd'] is None
    chain=d.get('follow',{})
    plan=d.get('first_decision',{}).get('pressure_example',{})
    z=chain.get('standing_orders')
    if z:
        assert not any(t in json.dumps(z) for t in ('"user"','"oid"','"profile"','"fen"','"price"','"shop"'))
    return dict(pages=n,field_stage=chain.get('field_chain_stage',False),stop=d.get('stop_reason') or chain.get('stop_reason'),
                CD=chain.get('exit_rechecks',0),paired=d['paired_windows'],locked_mills=plan.get('face_mills'),
                gallery=plan.get('gallery'),normalized=plan.get('normalized_mean'),initial_stress=plan.get('pressure_stress_234_usd'),standing=z)

def report():
    a,b=[{k:collect(w,k) for k in CASES} for w in ('legacy317','base327')]
    assert a==b
    return dict(synthetic=True,real_windows=0,cases=a)

if __name__=='__main__':print(json.dumps(report(),indent=2,sort_keys=True))
