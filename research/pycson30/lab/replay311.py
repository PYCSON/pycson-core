"""Reproduce the paired-panel audit offline. Work on a new copy only."""
import sys,subprocess,os,shutil,hashlib,json
from pathlib import Path
def run():
    origin=Path(__file__).resolve().parent
    here=origin.parent
    frozen=list(here.glob('freeze_*311.sha256'));assert len(frozen)==3
    for p in frozen:
        rows=p.read_text().splitlines();assert len(rows)==8
        for row in rows:
            h,f=row.split()
            assert hashlib.sha256((origin/f).read_bytes()).hexdigest()==h
    out=here/('recheck311' if '--quick'in sys.argv else 'rerun311')
    out.mkdir();w=out/'work';w.mkdir()
    lab=out/'lab'
    shutil.copytree(origin,lab,ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copytree(here/'app',out/'app',ignore=shutil.ignore_patterns('__pycache__','Reports'))
    os.chdir(lab)
    os.environ.update(OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',PYTHONUTF8='1')
    def py(p,*args):subprocess.run([sys.executable,p,*args],check=True)
    if '--quick' not in sys.argv:
        for b in ('caps311','pool311','sieve311'):
            subprocess.run(['g++','-O3','-std=c++17',b+'.cpp','-o',str(w/b)],check=True)
        py('verify311.py')
        names='pulse ahead final38 hold38 noon later381 market39 future39 base310 next310 last310 start311 later311 end311'.split()
        for pattern in ('route311_*.gz','rent311_*.gz','front311_*.gz','refine311_*.gz','follow311.gz','shock311.gz','goal311.gz','union311.gz'):
            for old in lab.glob(pattern):old.unlink()
        py('union311.py')
        py('routes311.py',*names,'union311')
        py('rent311.py',*names,'union311')
        py('trigger311.py',*names)
        py('frontier311.py',*names)
        py('follow311.py')
        py('shock311.py')
        py('goal311.py')
    py('rollup311.py')
    if (out/'app'/'report311.py').exists():py('../app/report311.py','../aggregate311.json','../replayed311.html')
    a,b=(json.loads((root/'aggregate311.json').read_text(encoding='utf8')) for root in (here,out))
    assert a['tests']==b['tests']
    for x,y in zip(a['panels'],b['panels'],strict=True):
        assert x['meta']==y['meta'] and x['bounds']==y['bounds'] and x['flags']==y['flags']
        assert abs(x['pooled']-y['pooled'])<1e-6
    assert a['follow']==b['follow']
    assert a['goal']==b['goal']
    assert [[p[k]for k in ('panel','group','goal','bps')]for p in a['shock']]==[[p[k]for k in ('panel','group','goal','bps')]for p in b['shock']]
    print('Reproduced all price bounds and follow-ups. Same complete aggregate:',a==b)
if __name__=='__main__':run()
