"""Offline research replay. Only writes to a new folder outside this input."""
import sys,subprocess,os,shutil,hashlib,json
from pathlib import Path
def run():
    origin=Path(__file__).resolve().parent
    here=origin.parent
    for p in here.glob('frozen_*310.sha256'):
        for row in p.read_text().splitlines():
            h,f=row.split()
            assert hashlib.sha256((origin/f).read_bytes()).hexdigest()==h
    out=here/('recheck310' if '--quick'in sys.argv else 'rerun310')
    out.mkdir();w=out/'work';w.mkdir()
    lab=out/'lab'
    shutil.copytree(origin,lab,ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copytree(here/'app',out/'app',ignore=shutil.ignore_patterns('__pycache__','Reports'))
    os.chdir(lab)
    os.environ.update(OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',PYTHONUTF8='1')
    def py(p,*args):subprocess.run([sys.executable,p,*args],check=True)
    if '--quick' not in sys.argv:
        for b in ('basket310','screen310'):
            subprocess.run(['g++','-O3','-std=c++17',b+'.cpp','-o',str(w/b)],check=True)
        py('verify310.py')
        py('verifycapacity310.py')
        names='pulse ahead final38 hold38 noon later381 market39 future39 base310 next310 last310'.split()
        for pattern in ('pair310_*.gz','result310_*.gz','drop310_*.gz','refined310.gz','capacity310.gz'):
            for old in lab.glob(pattern):old.unlink()
        py('experiment310.py',*names)
        py('tight310.py')
        py('capacity310.py')
        py('knock310.py',*names)
        py('disjoint310.py',*names)
    py('rollup310.py')
    if (out/'app'/'report310.py').exists():py('../app/report310.py','../aggregate310.json','../replayed310.html')
    a,b=(json.loads((root/'aggregate310.json').read_text(encoding='utf8')) for root in (here,out))
    assert a['tests']==b['tests']
    for x,y in zip(a['panels'],b['panels'],strict=True):
        assert x['meta']==y['meta'] and x['bound']==y['bound']
    print('Reproduced all price bounds. Same complete aggregate:',a==b)
if __name__=='__main__':run()
