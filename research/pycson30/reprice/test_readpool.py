"""Invented listings in temporary SQLite only. Optional --writers accepts journal316.py files."""
import importlib.util
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zlib

if (Path(__file__).resolve().parent.parent/'observer').is_dir():
    sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'observer'))
import cue
import readpool as rp

T = 1800000000000
UMP = 'StatTrak™ UMP-45 | Neo-Noir (Well-Worn)'
AUG = 'StatTrak™ AUG | Death by Puppy (Field-Tested)'
NAMES = (UMP, AUG, *rp.OUTPUTS, UMP.replace('StatTrak™ ',''), 'AK-47 | Falak (Field-Tested)')


def alias(n):
    return format(n,'032x')


def pack(rows):
    return zlib.compress(json.dumps(rows).encode())


def first(db, end=T+200000):
    return next(rp.frames(db,T+1000,end))


def generated_trace(orders):
    import buyer327
    public=[dict(id=i,by=r[3],filters=None) for i,r in enumerate(orders)]
    public.extend([dict(id=100,by='test',filters={'float_max':.2}),
                   dict(id=101,by='',filters=None),dict(id=102,filters=None),
                   dict(id=103,by=5,filters=None),dict(id=104,by=False,filters=None)])
    return buyer327.trace(public,set(),[dict(buyer=r[3]) for r in orders],lambda x:x['id']<=100)


class TestReadPool(unittest.TestCase):
    def setUp(self):
        db=self.db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.executescript("""PRAGMA user_version=316;
            CREATE TABLE instrument(n INTEGER PRIMARY KEY,name TEXT);
            CREATE TABLE scan(seq INTEGER PRIMARY KEY,sid,start_ms,end_ms,kind,calls,size,packed);
            CREATE TABLE health(seq INTEGER PRIMARY KEY,sid,ms,kind,reason,value);""")
        db.executemany('INSERT INTO instrument VALUES(?,?)',enumerate(NAMES,1))
        db.executemany("INSERT INTO health VALUES(NULL,1,?,'traffic','',10)",
                       [(T+n,) for n in range(0,300001,5000)])
        self.asks=[[1,alias(1),2591,.401,1,4,'instant'],[2,alias(2),3102,.17,2,5,'regular'],
                   [1,alias(3),1,.401,1,4,'manual'],[1,alias(4),1,.12,1,4,'regular'],
                   [7,alias(5),1,.401,1,4,'instant'],[8,alias(6),1,.21,1,4,'instant']]
        self.orders=[[3,alias(80),24000,alias(10),1],[3,alias(81),25000,alias(10),5],
                     [4,alias(82),34300,None,2],[5,alias(83),41500,alias(30)],
                     [6,alias(84),19500,alias(40),3]]
        for i in range(5):
            t=T+60000*i
            for seq,start,end,k,key,rows in [(2*i+1,t,t+1000,'asks','rows',self.asks),
                                           (2*i+2,t+2500,t+4000,'bids','orders',self.orders)]:
                db.execute('INSERT INTO scan VALUES(?,1,?,?,?,1,?,?)',
                           (seq,start,end,k,len(rows),pack({key:rows})))
        db.commit()

    def test_readonly_sliding_and_aliases(self):
        self.db.execute('PRAGMA query_only=ON')
        before=self.db.total_changes
        f=list(rp.frames(self.db,T+1000,T+184000))
        self.assertEqual([x['seq'] for x in f],[3,5,7])
        self.assertEqual([x['counts']['sheets'] for x in f],[3,2,1])
        x=f[0]
        self.assertEqual([x[k]-T for k in 'abcd'],[1000,61000,121000,181000])
        self.assertEqual([x[k]-T for k in ('b_start','b_end')],[60000,61000])
        self.assertEqual([r['name'] for r in x['asks'][1]],[UMP,AUG])
        self.assertEqual(x['asks'][1][1]['wear'],'0.17')
        self.assertEqual(len({r['bucket'] for r in x['asks'][1]}),2)
        self.assertEqual(x['raw'][0][0][0],dict(buyer=alias(10),mills=25000,remaining=5))
        self.assertIsNone(x['raw'][0][1][0]['buyer'])
        self.assertIsNone(x['raw'][0][2][0]['remaining'])
        z=x['counts']['stages'][0]
        self.assertEqual((z['span_ms'],z['gap_ms']),(4000,1500))
        self.assertEqual(z['orders'],[2,1,1,1])
        self.assertEqual(z['distinct'],[1,0,1,1])
        self.assertEqual(z['distinct_with_quantity'],[1,0,0,1])
        self.assertEqual(x['counts']['orders'],15)
        self.assertNotIn(alias(10),json.dumps(x['counts']))
        self.assertEqual(before,self.db.total_changes)
        self.assertEqual(next(rp.frames(self.db,T+61000,T+184000))['seq'],5)

    def test_end_inclusive_and_no_future(self):
        early=first(self.db,T+61000)
        self.assertEqual(early['raw'],[None]*3)
        late=first(self.db,T+181000)
        self.assertEqual(late['asks'][1],early['asks'][1])
        self.assertEqual(late['d'],T+181000)
        self.assertIsNone(late['raw'][2])
        self.assertIsNone(first(self.db,T+180999)['d'])
        self.assertEqual(first(self.db,T+184000)['counts']['sheets'],3)

    def test_trace_coverage_and_all_titles(self):
        x=first(self.db)
        self.assertIsNone(x['counts']['buyer_trace327'])
        self.assertEqual(x['counts']['trace_labels'],[])
        self.assertFalse(x['counts']['stages'][0]['has_focus'])
        self.assertEqual(x['counts']['stages'][0]['trace_status'],'missing')
        orders=self.orders+[[7,alias(99),900,alias(50),1]]
        trace=generated_trace(orders)
        data=dict(orders=orders,buyer_trace327=trace,wax_window=dict(opaque=alias(88)))
        self.db.execute('UPDATE scan SET packed=?,size=? WHERE seq IN (4,8)',(pack(data),len(orders)))
        x=first(self.db)
        c=x['counts']
        self.assertEqual(c['trace_labels'],['B','D'])
        self.assertEqual((c['focus_sheets'],c['trace_sheets'],c['sheets']),(2,2,3))
        self.assertEqual(c['stages'][0]['buyer_trace327'],trace)
        self.assertEqual(c['stages'][0]['orders'],[2,1,1,1])
        self.assertEqual(c['buyer_trace327']['stored'],12)
        self.assertEqual(c['buyer_trace327']['conditional'],2)
        self.assertEqual([c['buyer_trace327']['by_'+k] for k in
                          ('missing','null','blank','integer','other')],[2]*5)
        self.assertNotIn(alias(88),json.dumps(c))
        partial=first(self.db,T+181000)['counts']
        self.assertEqual(partial['trace_labels'],['B'])
        self.assertIsNone(partial['stages'][2]['has_focus'])
        self.assertEqual(partial['stages'][2]['trace_status'],'unobserved')

    def test_invalid_trace_cannot_taint_legacy_or_forge_coverage(self):
        good=generated_trace(self.orders)
        for trace in [None,[],dict(good,stored=900),dict(good,private='secret'),
                      dict(good,eligible_integer=1),dict(good,by_blank=True)]:
            self.db.execute('UPDATE scan SET packed=? WHERE seq=4',
                            (pack(dict(orders=self.orders,buyer_trace327=trace)),))
            x=first(self.db)
            self.assertEqual(x['counts']['stages'][0]['trace_status'],'invalid')
            self.assertNotIn('secret',json.dumps(x['counts']))
            self.assertIsNone(x['counts']['buyer_trace327'])
            self.assertEqual(x['counts']['orders'],15)
        with patch.dict(sys.modules,{'buyer327':None}):
            self.assertEqual(first(self.db)['counts']['stages'][0]['trace_status'],'unavailable')

    def test_lost_C_does_not_replace_B_or_substitute_D(self):
        baseline=first(self.db)
        self.db.execute('DELETE FROM scan WHERE seq=5')
        x=first(self.db,T+244000)
        self.assertEqual(x['asks'][:2],baseline['asks'][:2])
        self.assertEqual(x['raw'][0],baseline['raw'][0])
        self.assertEqual(x['asks'][2:],[None,None])
        self.assertEqual(x['raw'][1:],[None,None])
        self.assertEqual(x['counts']['gaps'],['C_unobserved','D_previous_gap'])

    def test_restart_and_missing_middle(self):
        self.db.execute('UPDATE scan SET sid=2 WHERE seq>=5')
        self.assertIsNone(first(self.db)['c'])
        self.db.execute('DELETE FROM scan WHERE seq=2')
        self.assertFalse(list(rp.frames(self.db,T,T+184000)))

    def test_traffic_breaks_and_failed_read(self):
        self.db.execute("INSERT INTO health VALUES(NULL,1,?,'lost','',1)",(T+92000,))
        self.assertIsNone(first(self.db)['c'])
        self.db.execute("DELETE FROM health WHERE ms BETWEEN ? AND ?",(T+20000,T+35000))
        self.assertFalse(list(rp.frames(self.db,T,T+64000)))

    def test_late_and_slow(self):
        for span in [30000,30001]:
            self.db.execute('UPDATE scan SET end_ms=? WHERE seq=4',(T+60000+span,))
            x=first(self.db)
            self.assertEqual(x['counts']['stages'][0]['within_30s'],span==30000)
            self.assertIsNotNone(x['raw'][0])
        self.db.execute('UPDATE scan SET start_ms=?,end_ms=? WHERE seq=5',(T+150000,T+151000))
        self.assertEqual(first(self.db)['counts']['stages'][1]['status'],'late_scan')

    def test_invalid_payload_and_empty_book_are_distinct(self):
        self.db.execute("UPDATE scan SET packed=?,size=0 WHERE seq=4",(pack({'orders':[]}),))
        self.assertEqual(first(self.db)['raw'][0],[[],[],[],[]])
        self.db.execute("UPDATE scan SET packed=? WHERE seq=4",(b'bad',))
        self.assertEqual(first(self.db)['raw'],[None]*3)

    def test_malformed_fields(self):
        data=[[3,alias(2),24000,'NOT_AN_ALIAS',True],[6,alias(3),7,alias(3),0]]
        self.db.execute("UPDATE scan SET packed=?,size=2 WHERE seq=4",(pack({'orders':data}),))
        x=first(self.db)
        self.assertEqual(x['raw'][0][0],[dict(buyer=None,mills=24000,remaining=None)])
        self.assertFalse(x['raw'][0][3])
        self.assertEqual(x['counts']['stages'][0]['exhausted'],1)

    def test_version_and_clock_order(self):
        self.db.execute('UPDATE scan SET start_ms=? WHERE seq=3',(T+3000,))
        self.assertFalse(list(rp.frames(self.db,T,T+64000)))
        self.db.execute('PRAGMA user_version=315')
        with self.assertRaisesRegex(ValueError,'wrong_schema'):
            list(rp.frames(self.db,T,T+64000))


def check_writer(file):
    spec=importlib.util.spec_from_file_location('writer',Path(file).resolve())
    lib=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lib)
    has_trace='buyer_trace327' in Path(file).read_text(encoding='utf8')
    with TemporaryDirectory() as tmp:
        home=Path(tmp)
        w=lib.Journal(home,True,60)
        try:
            events=[dict(kind='traffic',ts=T//1000+n,seen=5,invalid=0) for n in range(0,186,5)]
            for i in range(4):
                t=T//1000+60*i
                asks=[dict(name=UMP,id='i'+str(k),mills=3000+k,wear=.40+k*.0001,
                           paint=42,seed=21,delivery='instant') for k in range(6)]
                asks += [dict(name=AUG,id='i'+str(k),mills=3300+k,wear=.17+k*.0001,
                           paint=43,seed=15,delivery='regular') for k in range(6,10)]
                orders=[dict(name=name,id='o'+str(j)+'-'+str(k),mills=23000+j*100-k,
                             buyer='b'+str(k) if k<5 else None,remaining=k+1)
                        for j,name in enumerate(rp.OUTPUTS) for k in range(6)]
                extra={}
                if has_trace:
                    extra['buyer_trace327']=generated_trace(
                        [[0,r['id'],r['mills'],r['buyer']] for r in orders])
                events.extend([dict(kind='asks',ts=t+1,data=dict(started=t,ended=t+1,calls=1,rows=asks,coverage={})),
                    dict(kind='bids',ts=t+4,data=dict(started=t+2,ended=t+4,calls=1,orders=orders,
                        book={},known={},truncated={n:False for n in rp.OUTPUTS},**extra))])
            w.batch(sorted(events,key=lambda e:e['ts']))
            with cue.read(home/lib.DB) as db:
                x=first(db)
                assert x['counts']['sheets']==3 and x['counts']['orders']==72
                assert x['counts']['trace_labels']==(list('BCD') if has_trace else [])
                if has_trace:
                    assert x['counts']['buyer_trace327']['by_missing']==3
                    assert x['counts']['buyer_trace327']['identified']==60
                    assert x['counts']['buyer_trace327']['symbols']==15
                assert all(s['distinct']==[5]*4 for s in x['counts']['stages'])
                assert all(len(r)==10 for r in x['asks'])
                assert x['raw'][0][0][0]['buyer']==w.alias('buyer','b0').hex()
                assert x['asks'][1][0]['key']==w.alias('item','i0').hex()
                print('PASS simulated WAL, four asks, three exit sheets, 72 generated rows,',
                      x['counts']['trace_sheets'],'traces')
        finally:
            w.close()


if __name__=='__main__':
    if sys.argv[1:2]==['--writers']:
        for path in sys.argv[2:]:
            check_writer(path)
    else:
        unittest.main()
