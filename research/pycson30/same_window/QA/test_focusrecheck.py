"""Synthetic bounds and cross-scan checks, no desktop or credentials."""
from pathlib import Path
import sys,unittest,sqlite3,json,zlib
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import focusrecheck as r


class Recheck(unittest.TestCase):
    def test_budget(self):
        for n in (4,7,8):
            edge=4000*(n-1)+250*n
            self.assertFalse(r.slow(edge-1,n))
            self.assertTrue(r.slow(edge,n))

    def test_step(self):
        self.assertEqual([r.step((j,5,1),65,1) for j in range(4)],[1,2,3,0])
        for t,e in ((155,1),(5,1),(65,2)):
            self.assertEqual(r.step((0,5,1),t,e),0)
        self.assertEqual(r.step(None,60,1),0)

    def test_origin(self):
        old={i:[1] for i in range(8)}
        now=old|{8:[1]}
        summary=r.provenance(old,now,0,[1,50],dict(accepted=[8]),50)
        self.assertEqual(summary['fresh_ids'],1)
        for trace,ids in (([1,51],[8]),([2,50],[8]),([1,50],[]),([1,50],[1,8]),([1,50],[8,8])):
            with self.assertRaises(ValueError):
                r.provenance(old,now,0,trace,dict(accepted=ids),50)
        with self.assertRaises(ValueError):
            r.provenance(old,old|{1:[2]},0,[1,50],{},50)

    def test_fresh(self):
        def frame(seq,t,end,n):
            rows=[[1,f'{i:032x}',3000,.35,1,None,'instant'] for i in range(n)]
            return seq,1,t,end,'asks',n,zlib.compress(json.dumps(dict(rows=rows)).encode())
        frames=frame(1,0,5000,8),(2,1,9000,13200),frame(3,60000,60500,9)
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.executescript("""create table scan(seq,calls);insert into scan values(1,2),(2,2),(3,1);
        create table tape(sid,ms,kind,item,n);""")
        prev=dict(require_close=True)
        route=dict(prev,recheck=[1,0],arrivals=dict(accepted=[f'{8:032x}']))
        for t,k,n in [(5000,'new',1),(60000,'new',1),(5100,'update',1),(5100,'new',2)]:
            db.execute('insert into tape values(1,?,?,?,?)',(t,k,(8).to_bytes(16,'big'),n))
            with self.assertRaises(ValueError):r.audit(db,frames,prev,route)
        db.execute("insert into tape values(1,5100,'new',?,1)",((8).to_bytes(16,'big'),))
        self.assertEqual(r.audit(db,frames,prev,route)['returned'],8)
        db.execute('update scan set calls=2 where seq=3')
        with self.assertRaises(ValueError):r.audit(db,frames,prev,route)
