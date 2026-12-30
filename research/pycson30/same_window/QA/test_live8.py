"""Temporary SQLite and virtual BUFF panel. No external requests."""
import contextlib,io,json,sqlite3,sys,unittest,zlib
from pathlib import Path
from unittest.mock import patch
import test_one as fx
from test_one import T
import cue,live8,engine,ready_writer


def panel_case(writer,mode):
    with patch.object(ready_writer.repeat8,'Observed',live8.Observed),contextlib.redirect_stdout(io.StringIO()):
        return ready_writer.run(writer,mode)


class Admission(unittest.TestCase):
    setUp=fx.Test.setUp
    frame=fx.Test.frame
    traffic=fx.Test.traffic

    def thin(self):
        self.writer.execute("update scan set size=7,packed=? where seq=1",
            (zlib.compress(json.dumps(dict(rows=[[1+i//6,format(i,'032x'),3000,r['wear'],None,None,'instant']
                for i,r in enumerate(fx.materials()[:7])])).encode()),))
        self.writer.commit()

    def play(self,entry=live8.Observed,change=False):
        self.thin()
        ticks=[T-29000]
        def advance(delay):
            if ticks[0]<T:
                self.frame(T)
                ticks[0]=T+260
            else:
                self.frame(T+30000,False)
                self.traffic(T+3000,T+60000)
                self.frame(T+60000)
                if change:self.writer.execute('update session set sid=2')
                ticks[0]=T+60260
            self.writer.commit()
        s=entry(self.path,self.folder/'Reports',lambda:ticks[0],advance,lambda:ticks[0]/1000)
        with contextlib.redirect_stdout(io.StringIO()):
            reply=s.arm()
        return s,reply

    def test_old_skips(self):
        s,reply=self.play(engine.One)
        self.assertTrue(reply['skip'])
        self.assertEqual(s.pin.seq,3)

    def test_first_eligible(self):
        s,reply=self.play()
        self.assertEqual(reply,dict(ok=True,end=T+60000))
        self.assertEqual(s.admission['skipped_before_pages'],1)
        self.assertEqual(s.admission['local_checks'],2)
        self.assertEqual(len(s.prelocked8),8)
        self.assertEqual(s.pin.seq,5)

    def test_restart(self):
        with self.assertRaises(cue.Stop):self.play(change=True)

    def test_discover(self):
        default=self.folder/'Market316'/'observations316.sqlite3'
        for folder in live8.MARKETS:
            p=self.folder/folder/default.name
            p.parent.mkdir()
            with contextlib.closing(sqlite3.connect(p)) as db:
                self.writer.backup(db)
                self.assertEqual(live8.locate(default,T-29000),(p,1))
                db.execute("update session set state='stopped'")
                db.commit()
        with self.assertRaises(cue.Stop):live8.locate(default,T-29000)
        for folder in ('Market316','Market322'):
            with contextlib.closing(sqlite3.connect(self.folder/folder/default.name)) as db:
                db.execute("update session set state='running'")
                db.commit()
        with self.assertRaises(cue.Stop):live8.locate(default,T-29000)

    def test_late_invalidation(self):
        # A correction posted during the four-page read cannot substitute a spare.
        for name in ('legacy317','base327'):
            writer=Path(__file__).resolve().parents[2]/'observer'/'fixtures'/name/'journal316.py'
            for mode in ('','_lost','_buyer','_spare','_thin'):
                with self.subTest(name=name,mode=mode):
                    d,n,_=panel_case(writer,'source8_pair_pool'+mode)
                    self.assertEqual(d['live8']['pinned_before_pages'],8)
                    self.assertEqual(d['live8']['pinned_mills'],24028)
                    self.assertEqual(d['support8']['through_b1'],8)
                    self.assertEqual(n,4 if mode=='_thin' else 8)
                    self.assertFalse(d['execution_verified'])
                    if mode=='_thin':continue
                    r=d['repeat8']
                    self.assertEqual(r['through_b2'],7 if mode=='_lost' else 8)
                    if mode=='_buyer':self.assertEqual(r['same_accounts'],[4,5,5,5])
                    if not mode or mode=='_spare':self.assertEqual(r['same_top5'],[5]*4)

    def test_timing(self):
        writer=Path(__file__).resolve().parents[2]/'observer'/'fixtures'/'legacy317'/'journal316.py'
        for case in ('early','tie','mid','rise'):
            d,n,_=panel_case(writer,'source8_ten_'+case)
            if case=='early':
                self.assertEqual(d['ten_window']['status'],'two_reads')
                self.assertEqual(d['live8']['first_pass']['through_b1'],8)
            else:
                self.assertNotIn('ten_window',d)
                self.assertEqual(d['stop_reason'],'material_drop' if case=='rise' else 'no_ten')
                if case=='rise':self.assertEqual(d['support8']['through_b1'],7)

    def test_fixed_against_pairs(self):
        import random,time
        from itertools import combinations
        from fractions import Fraction as F
        from dataclasses import replace
        import ten
        rng=random.Random(426)
        for t in range(160):
            def lot(i):
                return ten.Lot(str(i),i%2,rng.randrange(1,200),F(rng.randrange(51),50),
                    i<8 or bool(rng.randrange(2)),(i if i<8 else rng.randrange(6,19),),
                    1,None,0,rng.randrange(6) if i>=8 else 0,'B',gated=True)
            rows=list(map(lot,range(20)))
            a=F(rng.randrange(0,90),100)
            b=a+F(1,10)
            solver=live8.Fixed(rows[:8],rows,5)
            for g in [4,5,6]:
                found=solver.minimum(g,a,b,time.perf_counter()+1)
                pairs=[]
                for r,s in combinations(rows[8:],2):
                    group=rows[:8]+[r,s]
                    if (len({x.bucket for x in group})==10 and sum(x.family==0 for x in group)==g
                        and sum(x.base for x in group)<=9 and max(x.quote_since for x in group)<5
                        and a<=sum(x.wear for x in group)/10<b):
                        pairs.append(r.cost+s.cost)
                self.assertEqual(min(pairs,default=None),sum(r.cost for r in found[8:]) if found else None)
                if found:self.assertEqual(found[:8],rows[:8])
            newer=[replace(rows[0],cost=1+rows[0].cost)]+rows[1:]
            self.assertFalse(live8.Fixed(rows[:8],newer,5).spare)
