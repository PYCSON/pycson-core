"""Compatibility with the two archived collectors, using temporary synthetic WALs."""
import sys,io,contextlib,hashlib,json
from pathlib import Path
from unittest.mock import patch
import ready_writer as w
import calibration as c

def probe(path,mode):
    reports=[]
    class Spy(c.Observed):
        def second_report(self):
            z=super().second_report()
            if z:reports.append(z)
            return z
    with patch.object(w.ready,'Gated',Spy),contextlib.redirect_stdout(io.StringIO()):
        pages=w.run(path,mode)
    if mode=='withdraw':
        assert pages==4 and not reports
        return dict(pages=pages)
    assert pages==16 and len(reports)==1
    z=reports[0]
    assert z['added_samples']==0 and not z['execution_verified']
    assert z['status']=='bounded'
    assert c.present({'second_birth':z})
    return dict(pages=pages,result=z)

if __name__=='__main__':
    all_results=[]
    for arg in sys.argv[1:]:
        path=Path(arg).resolve()
        data={k:probe(path,k) for k in ['event','eventWide','withdraw']}
        if all_results:assert data==all_results[-1]['data']
        all_results.append(dict(writer_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),data=data))
    assert len(all_results)==2
    print(json.dumps(dict(synthetic=True,real_windows=0,writers=all_results),sort_keys=True,indent=2))
