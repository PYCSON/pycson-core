import sys
from pathlib import Path
LAB=Path(__file__).resolve().parent
sys.path.insert(0,str(LAB.parent/'app'))
from cost37 import *
def dump(name,data):save(LAB/(name+'.gz'),data)
def get(name):return load(LAB/(name+'.gz'))
def show(x,k):
    v=x['plan'];return (x['status'],round(v['ev'][k],6)if v else None,v and v['label'])
