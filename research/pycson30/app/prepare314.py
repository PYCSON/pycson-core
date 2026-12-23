"""Offline, optional initializer. Only item identifiers, codes and wear readings.
Use a trusted personal 3.7 package. Do not publish the generated private file."""
import gzip
import json
from pathlib import Path
import zipfile
from core314 import LOOKUP,check,asset
from observe314 import PAINT,skin,numeric


def decode(records):
    check(type(records) is list and len(records)<=500)
    d={}
    signatures=set()
    for i,code,w in records:
        check(type(i) is str and numeric(i) and i not in d)
        s=skin(code,w)
        sig=asset(s,w)
        if sig in signatures:
            continue
        signatures.add(sig)
        d[i]=dict(name=LOOKUP[code],code=code,w=w,seed=None,paint=PAINT[code],s=s)
    return d


def load(folder):
    f=folder/'warm314.json'
    if not f.exists() or (folder/'OFFLINE_ONLY').is_file():
        return {}
    check(f.is_file() and f.stat().st_size<=150000)
    return decode(json.loads(f.read_text(encoding='ascii')))


def create(src,out):
    names={v:k for k,v in LOOKUP.items()}
    with zipfile.ZipFile(src) as z:
        member=z.getinfo('PYCSON_3_7_Windows/seed37.gz')
        check(member.file_size<2000000)
        with z.open(member) as f,gzip.GzipFile(fileobj=f) as stream:
            raw=stream.read(8000001)
            check(len(raw)<=8000000)
    data=json.loads(raw)['Cla_Normal']['d']
    result=[]
    for i,x in data.items():
        if x[1] not in names:
            continue
        code=names[x[1]]
        check(x[4]==PAINT[code])
        result.append([i,code,float(x[2])])
    check(len(decode(result))==len(result))
    with out.open('x',encoding='ascii') as f:
        json.dump(result,f,separators=(',',':'))
    return len(result)


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument('windows37',type=Path)
    p.add_argument('destination',type=Path,help='Private warm314.json outside the repository')
    args=p.parse_args()
    print('Private discovery references',create(args.windows37,args.destination))
