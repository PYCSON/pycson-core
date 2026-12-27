"""Build the Windows source release from a strict allowlist. No network I/O."""
import ast
from hashlib import sha256
from importlib import metadata
from pathlib import Path
import sys
from zipfile import ZipFile, ZIP_DEFLATED

ROOT=Path(__file__).resolve().parent
PREFIX='PYCSON_3.16'
FILES="""Start316.cmd README316.txt scope316.json
window316.py monitor316.py journal316.py feed316.py stream316.py
collector.py diagnostic.py core314.py routes314.py target314.py
engine315.py observe314.py speed314.py pulse315.py""".split()


def build(out,prefix=PREFIX,allowlist=FILES):
    dep=metadata.distribution('websockets')
    if dep.version!='16.0':raise RuntimeError('Expected websockets 16.0')
    files={path:(ROOT/path).read_bytes() for path in allowlist}
    for f in dep.files or ():
        name=f.as_posix()
        if name=='websockets-16.0.dist-info/licenses/LICENSE':
            name='websockets/LICENSE.txt'
        elif not (name.startswith('websockets/') and name.endswith('.py')):
            continue
        if '..' in Path(name).parts:raise ValueError('Unexpected dependency path')
        files[name]=dep.locate_file(f).read_bytes()
    for f in ('LICENSE.txt','sync/client.py','sync/server.py','__init__.py'):
        if not files.get('websockets/'+f):raise ValueError('Incomplete package')
    for path,body in files.items():
        if path.endswith('.py'):ast.parse(body,filename=path,feature_version=(3,10))
        if path.endswith(('.cmd','.txt')) and '/' not in path:
            s=body.decode('utf-8-sig').replace('\r\n','\n').replace('\n','\r\n')
            files[path]=s.encode('ascii' if path.endswith('.cmd') else 'utf-8-sig')
    sums=''.join(sha256(body).hexdigest()+'  '+p+'\n' for p,body in sorted(files.items()))
    files['SHA256SUMS.txt']=sums.encode('ascii')
    out.mkdir(parents=True,exist_ok=True)
    archive=out/(prefix+'.zip')
    with ZipFile(archive,'x',compression=ZIP_DEFLATED,compresslevel=9) as z:
        for p,data in sorted(files.items()):z.writestr(prefix+'/'+p,data)
    return archive


if __name__=='__main__':
    if len(sys.argv)!=2:raise SystemExit('python build316.py OUTPUT_DIRECTORY')
    print(build(Path(sys.argv[1])))
