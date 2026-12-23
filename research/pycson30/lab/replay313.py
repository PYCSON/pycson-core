"""Start in a clean extraction. Rebuild the two market screens and price replay."""
from pathlib import Path
from subprocess import check_call
import json,sys,os,math
ROOT=Path(__file__).resolve().parents[1]
def same(a,b):
    if isinstance(a,dict):
        assert a.keys()==b.keys()
        for k in a:same(a[k],b[k])
    elif isinstance(a,list):
        assert len(a)==len(b)
        for v,w in zip(a,b):same(v,w)
    elif isinstance(a,float):assert math.isclose(a,b,abs_tol=1e-5),(a,b)
    else:assert a==b,(a,b)
if __name__=='__main__':
    os.chdir(ROOT)
    assert (ROOT/'app/OFFLINE_ONLY').exists()
    os.environ.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
    (ROOT/'work').mkdir(exist_ok=True)
    def load():return json.loads((ROOT/'aggregate313.json').read_text('utf8'))
    orig=load()
    check_call(['g++','-std=c++17','-O3','lab/cross312.cpp','-o','work/cross312'])
    for name in ['solve','week','expand','single','result','test']:
        check_call([sys.executable,'lab/'+name+'313.py'])
    same(orig,load())
    print('3.13 replay matched.')
