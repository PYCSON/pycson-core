"""Build a deterministic portable Windows source bundle. No user material."""
import ast
from hashlib import sha256
from pathlib import Path
import sys
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

APP=Path(__file__).resolve().parents[1]/'app'
sys.path.insert(0,str(APP))
import pulse315

MODULES="""window3154 desk315 pulse315 collect315 engine315 collector diagnostic
core314 observe314 market314 watch314 target314 routes314 speed314 health314""".split()
PREFIX='PYCSON_3.15.4/'


def build(dest):
    docs={}
    for module in MODULES:
        path=APP/(module+'.py')
        data=path.read_bytes()
        ast.parse(data.decode(),feature_version=(3,10))
        docs[path.name]=data
    for name in ('README3154.txt','Start3154.cmd','Inventory3154.csv'):
        docs[name]=(APP/name).read_text(encoding='utf8').replace('\n','\r\n').encode()
    docs['TitleList3154.txt']=('\r\n'.join(sorted(pulse315.P['inputs']))+'\r\n').encode('utf-8-sig')
    docs['SHA256SUMS.txt']=''.join(sha256(v).hexdigest()+'  '+k+'\r\n'
                                   for k,v in sorted(docs.items())).encode()
    with ZipFile(dest,'x') as z:
        for k,v in sorted(docs.items()):
            z.writestr(ZipInfo(PREFIX+k,(2026,12,27,0,0,0)),v,compress_type=ZIP_DEFLATED)
    with ZipFile(dest) as z:
        if z.testzip() or any(z.read(PREFIX+k)!=v for k,v in docs.items()):
            raise IOError('invalid zip')
    print(len(docs),sha256(dest.read_bytes()).hexdigest())


if __name__=='__main__':
    build(Path(sys.argv[1]))
