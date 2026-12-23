"""Re-evaluate the de-identified archive with no network or credentials."""
from pathlib import Path
import subprocess,sys,os,hashlib
def run():
    lab=Path(__file__).resolve().parent;os.chdir(lab)
    work=lab.parent/'work';work.mkdir(exist_ok=True)
    def py(p,*args):subprocess.run([sys.executable,p,*args],check=True)
    subprocess.run(['g++','-O3','-std=c++17','sweep39.cpp','-o',str(work/'sweep39')],check=True)
    py('verify39.py')
    names='pulse ahead final38 hold38 noon later381 market39 future39'.split()
    for ln in (lab.parent/'frozen39.sha256').read_text().splitlines():
        h,p=ln.split()
        assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h
    py('deck39.py',*names)
    py('summarize39.py',*names)
    py('union39.py')
    py('loop39.py')
    from loop39 import lineups
    lineups('union39')
    py('recap39.py')
    py('../app/report39.py','../aggregate39.json','../replayed39.html')
    print('Verified replay in replayed39.html')
if __name__=='__main__':run()
