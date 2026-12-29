"""Both legacy writer fixtures, same simulated market. No external requests."""
import sys,io,contextlib,hashlib,json
from pathlib import Path
from unittest.mock import patch
import ready_writer as w
import firstbirth as f

def probe(path,mode):
    reports=[]
    class Spy(f.Observed):
        def first_report(self):
            z=super().first_report()
            reports.append(z)
            return z
    with patch.object(w.ready,'Gated',Spy),contextlib.redirect_stdout(io.StringIO()):
        pages=w.run(path,mode)
    assert len(reports)==1
    z=reports[0]
    assert z['added_samples']==0 and not z['execution_verified']
    assert f.present({'first_birth':z})
    return dict(pages=pages,result=z)

all_results=[]
for arg in sys.argv[1:]:
    path=Path(arg).resolve()
    data={k:probe(path,k) for k in ['event','eventWide','withdraw']}
    assert data['event']['result']['five_each_with_materials']=='clock_dependent'
    assert data['eventWide']['result']['five_each_with_materials']=='robust_time'
    assert data['withdraw']['pages']==4
    assert data['withdraw']['result']['originals_not_invalidated_at_B1']==9
    assert data['withdraw']['result']['conditional_pressure_only'] is None
    assert data['eventWide']['result']['originals_not_invalidated_at_B1']==10
    assert data['eventWide']['result']['conditional_pressure_only'] is not None
    if all_results:assert data==all_results[-1]['data']
    all_results.append(dict(writer_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),data=data))
assert len(all_results)==2
print(json.dumps(dict(synthetic=True,real_windows=0,writers=all_results),sort_keys=True,indent=2))
