"""Reproducible from the private reindexed replay bundle, with no network calls."""
from pathlib import Path
import sys,subprocess,hashlib,json,shutil
L=Path(__file__).resolve().parent;main=L.parent;work=main/'work'
def run(*args):subprocess.run(args,cwd=main,check=True)
def check():
    work.mkdir(exist_ok=True)
    expected=json.loads((main/'aggregate312.json').read_text(encoding='utf8'))
    for c in 'ABC':
        for row in (main/'locks312'/('lock'+c+'.sha256')).read_text().splitlines():
            h,n=row.split();assert Path(n).name==n and hashlib.sha256((L/n).read_bytes()).hexdigest()==h
    run('g++','-std=c++17','-O3','lab/cross312.cpp','-o','work/cross312')
    def do(k,*args):run(sys.executable,'lab/'+k+'312.py',*args)
    if '--full' in sys.argv:
        import gzip
        backup={p.name:json.loads(gzip.decompress(p.read_bytes())) for p in L.glob('screen312_*.gz')}
        try:
            for n in backup:shutil.copyfile(L/n,work/n)
            do('basket','A','B','C')
            for n,x in backup.items():assert x==json.loads(gzip.decompress((L/n).read_bytes())),n
        finally:
            for n in backup:
                if (work/n).is_file():shutil.copyfile(work/n,L/n)
    for k in ('stress','depth','pool'):do(k,'A','B','C')
    for k in ('track','accumulate','third','rollup'):do(k)
    assert json.loads((main/'aggregate312.json').read_text(encoding='utf8'))==expected
    run(sys.executable,'app/report312.py')
    print('Reproduced the published aggregate.')
if __name__=='__main__':check()
