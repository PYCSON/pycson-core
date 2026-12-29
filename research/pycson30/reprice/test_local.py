from pathlib import Path
import hashlib,itertools,json,random,sqlite3,tempfile,time,unittest
from fractions import Fraction as F
import desktop
from test_pricecut import T,make,alias,pack
import pricecut as pc


class Local(unittest.TestCase):
    def test_once_and_cursor(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'observations316.sqlite3'
            db=sqlite3.connect(path)
            make(db)
            db.close()
            folder=Path(d)/'Reports'
            before=hashlib.sha256(path.read_bytes()).hexdigest()
            a,n=desktop.run(path,folder,T+290000)
            self.assertFalse(a['first_lock_or_interruption'])
            self.assertEqual(a['counts']['deferred_B'],4)
            b,m=desktop.run(path,folder,T+500000)
            self.assertTrue(b['first_lock_or_interruption']['stress_pressure'])
            self.assertEqual(a['end_inclusive_ms'],b['begin_exclusive_ms'])
            self.assertEqual(desktop.run(path,folder,T+505000),(None,None))
            self.assertEqual(len(list(folder.glob('pc_cut_*.json'))),2)
            self.assertEqual(json.loads(n.read_text()),a)
            self.assertEqual(json.loads(m.read_text()),b)
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),before)

    def test_cannot_grant_names_or_reuse_after_decline(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        make(db,'legacy')
        for seq in (6,8):
            rows=[[j+3,alias(500+j*5+k),39000-k*1000-seq,None,1]
                  for j in range(4) for k in range(5)]
            db.execute('UPDATE scan SET packed=? WHERE seq=?',(pack(dict(orders=rows)),seq))
        x=pc.sweep(db,T,T+500000)
        self.assertEqual(x['anonymous_cut_only']['status'],'price_only_replay')
        self.assertNotEqual(x['anonymous_cut_only']['observations'][1]['pressure'],
                            x['anonymous_cut_only']['observations'][2]['pressure'])
        self.assertIsNone(x['first_lock_or_interruption'])
        self.assertEqual(x['real_confirmations'],0)

    def test_no_lookahead(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        make(db)
        b=pc.sweep(db,T,T+500000)['first_lock_or_interruption']
        db.execute('DELETE FROM scan WHERE seq>=5')
        a=pc.sweep(db,T,T+500000)['first_lock_or_interruption']
        self.assertEqual(a['reprice'],b['reprice'])
        self.assertEqual(a['status'],'C_missing_fresh_focus')
        self.assertFalse(a['paired_BCD'])

    def test_against_enumeration(self):
        rng=random.Random(127)
        for i in range(60):
            items=[]
            for n in range(13):
                role=rng.choice(['cut','new','held','held','held','held'])
                items.append(pc.ten.Lot(str(n),int(n<6),rng.randint(1,18),F(rng.randint(18,62),100),
                              role=='held',(n if n!=12 else 0,),1,1,0,0,role))
            opt={}
            for choice in itertools.combinations(items,10):
                g=sum(r.family==0 for r in choice)
                if len({x.bucket for x in choice})<10 or not any(r.source=='cut' for r in choice):continue
                if not 8<=sum(r.stable for r in choice)<=9:continue
                if not pc.wx.BASE[0]<=sum(r.wear for r in choice)/10<pc.wx.BASE[1]:continue
                opt[g]=min(opt.get(g,10**9),sum(r.cost for r in choice))
            solver=pc.ten.Finder(items)
            for g in range(1,10):
                picked=solver.minimum(g,*pc.wx.BASE,time.perf_counter()+1,require_new=True,require_cut=True)
                self.assertEqual(sum(r.cost for r in picked) if picked else None,opt.get(g))
