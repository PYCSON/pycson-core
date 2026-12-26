"""Build the minimal Python desktop bundle from the four anonymous demo snapshots."""
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
from hashlib import sha256
import argparse
import json
import sys
import ast

APP=Path(__file__).resolve().parents[1]/'app'
sys.path.insert(0,str(APP))
import collect315
import window315

NAMES='engine315 collect315 window315 collector diagnostic core314 observe314 market314 watch314 target314 routes314 speed314 health314'.split()
PREFIX='PYCSON_3_15_Windows/'


def build(folder,dest):
    docs={}
    for name in NAMES:
        data=(APP/(name+'.py')).read_bytes()
        ast.parse(data.decode(),feature_version=(3,10))
        docs[name+'.py']=data
    for name in ['Start315.cmd','README315.txt']:
        docs[name]=(APP/name).read_text(encoding='utf8').replace('\n','\r\n').encode()
    for code in window315.ROUTES:
        d=window315.load(folder/(code+'.json'))
        if set(d)!={'format','kind','code','rows','book','known','extra'} or d['kind']!='archive' or d['code']!=code:
            raise ValueError('unexpected private field or snapshot')
        if d['known'] or d['extra']!=0:raise ValueError('demo provenance')
        en,r=collect315.evaluate(d)
        if r['baseline']['q3'] or r['review'] or r['baseline']['action']!='negative_top':
            raise ValueError('demo result')
        docs['demo315/'+code+'.json']=json.dumps(d,ensure_ascii=False,allow_nan=False).encode()
    docs['SHA256SUMS.txt']=''.join(sha256(v).hexdigest()+'  '+k+'\n' for k,v in sorted(docs.items())).encode()
    with ZipFile(dest,'w',compression=ZIP_DEFLATED) as z:
        for k,v in sorted(docs.items()):z.writestr(PREFIX+k,v)
    with ZipFile(dest) as z:
        if z.testzip() or any(z.read(PREFIX+k)!=v for k,v in docs.items()):raise IOError('bundle')
        print('verified',len(docs),dest.stat().st_size)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('folder',type=Path)
    p.add_argument('dest',type=Path)
    a=p.parse_args()
    if a.dest.suffix!='.zip':p.error('zip output')
    build(a.folder,a.dest)
