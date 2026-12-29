"""Crash/restart on disposable directories only. Argument is the original journal316.py."""
import importlib.util,subprocess,sys,shutil,tempfile,os,hashlib
from pathlib import Path
def journal(f):
    spec=importlib.util.spec_from_file_location('writer',f)
    w=importlib.util.module_from_spec(spec);spec.loader.exec_module(w)
    return w
def push(w,t):
    for k in ('asks','bids'):
        w.batch([dict(kind=k,ts=t,data=dict(started=t-1,ended=t,rows=[],orders=[],book={},known={},truncated={},coverage={},calls=1))])
        t+=2
def run(file):
    lib=journal(file)
    with tempfile.TemporaryDirectory() as temp:
        folder=Path(temp)/'Market316'; folder.mkdir()
        p=subprocess.run([sys.executable,'-B',__file__,str(file),str(folder)],check=False)
        assert p.returncode==32 and (folder/(lib.DB+'-wal')).is_file()
        backup=Path(temp)/'backup'
        shutil.copytree(folder,backup)
        for f in (folder,backup):
            db=lib.Journal(f,True,60)
            try:
                assert db.db.execute('pragma quick_check').fetchall()==[('ok',)]
                assert db.db.execute('select state from session order by sid').fetchall()==[('interrupted',),('running',)]
                assert db.before['asks']==1 and db.before['bids']==1
                assert db.db.execute('select count(*) from scan').fetchone()==(2,)
                push(db,1800000060)
                assert db.db.execute('select sid,kind from scan order by seq').fetchall()==[(1,'asks'),(1,'bids'),(2,'asks'),(2,'bids')]
            finally: db.close()
        print('PASS synthetic crash, unopened folder copy with WAL, quick_check (both), interrupted, append 2 -> 4. writer SHA256',hashlib.sha256(file.read_bytes()).hexdigest())
if __name__=='__main__':
    if len(sys.argv)==2:run(Path(sys.argv[1]).resolve())
    elif len(sys.argv)==3:
        lib=journal(sys.argv[1]); target=Path(sys.argv[2])
        assert target.name=='Market316' and not any(target.iterdir())
        w=lib.Journal(target,True,60)
        push(w,1800000000);os._exit(32)
