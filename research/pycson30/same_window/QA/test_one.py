"""Only synthetic items and orders. Never run these writes against the market database."""
import json,hashlib,importlib.util,os,sqlite3,unittest,tempfile,time,zlib
from pathlib import Path
from unittest.mock import patch
import os,sys,subprocess,shutil,threading,http.client
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import cue,engine,main,join

T=1800000000000
NAMES=['StatTrak™ UMP-45 | Neo-Noir (Well-Worn)','StatTrak™ AUG | Death by Puppy (Field-Tested)']
def materials():
    return [dict(name=NAMES[i//6],id=str(i),wear=(.4 if i<6 else .16)+i*.00001,
                 mills=3000,delivery='instant') for i in range(12)]

def sample(start,span=13401):
    pages=[]
    for a,g in enumerate(cue.e.G):
        rr=[]
        for i in range(5):
            rr.append(dict(user=format(a*10+i+1,'032x'),oid=format(a*10+i+101,'032x'),
                order_type='text',uid_shape='valid',link='mismatch',cond=['none',None],
                fen=30000-i*100,active=True,num=['integer',1],real=['integer',0],frozen=['integer',0],
                created=['integer','s','past'],expiry=['null','unknown','unknown'],qty_ok=False,time_ok=False))
        stats=dict(rows=5,uid_missing=0,uid_null=0,uid_blank=0,uid_type=0,uid_invalid=0,uid_valid=5,
          profile_linked=0,conditioned=0,unknown_condition=0,invalid_quantity=5,expired_or_unknown=5,
          inactive_or_unknown=0,price_invalid=0,unrestricted=0,admissible=0,unique_raw=5,unique_unrestricted=0)
        s=start+(span-100)*a//3
        pages.append(dict(goods=g,stamp=[s,s+100,s//1000*1000],stats=stats,lines=[],diagnostic=dict(v=1,visible=5,rows=rr)))
    return dict(format='pycson.buff.passive.1',reason='complete',start=start-45000,stop=start+span+50,
                pages=pages,execution_verified=False)

class Test(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder=Path(self.tmp.name);self.path=self.folder/'synthetic.sqlite3'
        self.writer=sqlite3.connect(self.path)
        self.addCleanup(self.writer.close)
        self.writer.executescript('''pragma journal_mode=WAL;pragma user_version=316;
        create table session(sid,heartbeat_ms,state,with_http);
        create table scan(seq integer primary key,sid,start_ms,end_ms,kind,size,packed);
        create table instrument(n integer,name text);
        create table tape(sid,ms,seq,item,n,kind,mills,wear,delivery,paint);
        create table health(sid,ms,kind,value);''')
        self.writer.execute("insert into session values(1,?,'running',1)",(T-30000,))
        self.writer.executemany("insert into instrument values(?,?)",enumerate(NAMES,1))
        self.frame(T-58813);self.frame(T-35000,False);self.traffic(T-62000,T)
        self.writer.commit()
        with cue.read(self.path) as db:self.anchor=cue.arm(db,T-29000)
    def frame(self,end,ask=True):
        rows=[[1+i//6,format(i,'032x'),r['mills'],r['wear'],None,None,'instant'] for i,r in enumerate(materials())]
        pay={'rows':rows} if ask else {'orders':[]}
        self.writer.execute('insert into scan values(NULL,1,?,?,?,?,?)',(end-2000,end,'asks' if ask else 'bids',len(rows) if ask else 0,zlib.compress(json.dumps(pay).encode())))
        self.writer.execute('update session set heartbeat_ms=?',(end,))
    def traffic(self,a,b):
        self.writer.executemany("insert into health values(1,?,'traffic',1)",[(t,) for t in range(a,b+1,5000)])
    def activate(self,modify=None):
        t=[T-29000]
        def advance(delay):
            if t[0]==T-29000:
                self.frame(T)
                if modify: modify()
                self.writer.commit()
                t[0]=T+260
            else: t[0]+=round(delay*1000)
        self.t=t
        self.one=engine.One(self.path,self.folder/'Reports',lambda:t[0],advance,lambda:t[0]/1000)
        return self.one
    def ready(self):
        self.frame(T+30000,False)
        self.traffic(T+3000,T+35000)
        self.writer.execute('update session set heartbeat_ms=?',(T+35000,))
        self.writer.commit()
        self.t[0]=T+36000
    def payload(self):
        d=sample(T+1200);d['start']=T
        f=dict(count=20,exact=0,typed=0,different=20,unknown=0,keys=20,nested=20,
               split_keys=0,shared_nested=0,consistent_across_titles=0)
        q=dict(status='price_multiset',num=5,real=0,unfilled=5,unfrozen=5,ambiguous=0,unique=5,positive=5)
        return dict(record=d,profiles=f,rendered=[q.copy() for _ in range(4)])
    def test_round(self):
        one=self.activate()
        self.assertEqual(one.arm(),dict(ok=True,end=T))
        self.ready()
        before=list(self.writer.iterdump())
        self.assertTrue(one.finish(self.payload())['matched'])
        self.assertEqual(list(self.writer.iterdump()),before)
        data=json.loads(one.output.read_bytes())
        self.assertEqual(data['diagnostics']['compatible_quantity_rules'],['num','unfilled','unfrozen'])
        self.assertEqual(data['exit_observation']['strict_ids'],[0]*4)
        self.assertFalse(data['execution_verified']);self.assertIsNone(data['ev_usd'])
        self.assertNotIn(format(1,'032x'),one.output.read_text(encoding='utf8'))
        self.assertIn('未确认',engine.present(data))
        with self.assertRaises(ValueError):one.finish(self.payload())
        self.assertEqual(len(list(one.out.glob('*.json'))),1)
    def test_short_base_no_pages(self):
        def change():
            a=self.writer.execute('select packed from scan where seq=3').fetchone()[0]
            r=json.loads(zlib.decompress(a))['rows'][:7]
            self.writer.execute('update scan set size=7,packed=? where seq=3',(zlib.compress(json.dumps(dict(rows=r)).encode()),))
        one=self.activate(change)
        self.assertTrue(one.arm()['skip'])
        self.assertEqual(json.loads(one.output.read_bytes())['exit_pages'],0)
    def test_wear_exclusion(self):
        for x in [0,1]:
            a=engine.candidate([(i%2,x,1,True) for i in range(10)])
            if x:self.assertEqual(a['possible_supports'],[])
        self.assertEqual(engine.candidate([(i%2,.28,1,i<7) for i in range(12)])['possible_supports'],[])
        self.assertTrue(engine.candidate([(i%2,.28,1,True) for i in range(8)])['possible_supports'])
    def test_cut_after_arming(self):
        one=self.activate();one.arm();self.ready()
        self.writer.execute("insert into health values(1,?,'lost',1)",(T+5000,));self.writer.commit()
        self.assertFalse(one.finish(self.payload())['matched'])
        self.assertEqual(json.loads(one.output.read_bytes())['material_check']['status'],'health_gap')
    def test_no_cross_session(self):
        with self.assertRaises(cue.Stop):
            self.activate(lambda:self.writer.execute('update scan set sid=2 where seq=3')).arm()
    def test_no_changed_scan(self):
        one=self.activate();one.arm();self.ready()
        self.writer.execute('update scan set start_ms=start_ms+1 where seq=3');self.writer.commit()
        with self.assertRaises(cue.Stop):one.finish(self.payload())
    def test_late_mixed_and_duplicate(self):
        one=self.activate();one.arm();self.ready()
        for mutation in ['start','end','overlap','alias','qty','repeat','stale','wrong_order']:
            data=self.payload(); d=data['record'];pp=d['pages']
            if mutation=='start':d['start']=T-1
            if mutation=='end':d['stop']=T+30001
            if mutation=='overlap':pp[1]['stamp']=pp[0]['stamp']
            if mutation=='alias':data['profiles']['exact']=1
            if mutation=='qty':data['rendered'][3]['unique']=4
            if mutation=='repeat':pp[1]=pp[0]
            if mutation=='stale':pp[0]['stamp'][0]=T-100
            if mutation=='wrong_order':pp.reverse()
            with self.subTest(mutation=mutation),self.assertRaises((cue.Stop,ValueError)):
                one.state='armed';one.finish(data)
            self.assertIsNone(one.output)
    def test_material_gap_before(self):
        with self.assertRaises(cue.Stop):
            self.activate(lambda:self.writer.execute("insert into health values(1,?,'lost',1)",(T-1,))).arm()
    def test_readonly(self):
        with cue.read(self.path) as db:
            with self.assertRaises(sqlite3.OperationalError):db.execute('delete from scan')
            self.assertIsNone(cue.next_pin(db,self.anchor,T))
            with self.assertRaises(cue.Stop):cue.next_pin(db,self.anchor,T+85001)
    def test_loopback(self):
        one=self.activate()
        with main.Local(one) as s:
            self.assertEqual(s.server_address[0],'127.0.0.1')
            ext='chrome-extension://'+'f'*32
            def post(path,data,origin=ext,key=s.token,host=s.host):
                c=http.client.HTTPConnection('127.0.0.1',s.server_port,timeout=4)
                c.request('POST',path,json.dumps(data),headers={'Origin':origin,'Host':host,'Content-Type':'application/json','X-Pycson':key})
                s.handle_request()
                r=c.getresponse();body=r.read();c.close()
                return r.status,json.loads(body) if body else {}
            self.assertEqual(post('/arm',{},origin='https://buff.163.com')[0],403)
            self.assertEqual(post('/arm',{},key='bad')[0],403)
            self.assertEqual(post('/arm',{},host='example.com')[0],403)
            self.assertEqual(post('/finish',{})[0],409)
            self.assertEqual(post('/arm',{}),(200,dict(ok=True,end=T)))
            self.assertEqual(post('/arm',{})[0],409)
            self.ready()
            self.assertEqual(post('/finish',{},origin='chrome-extension://'+'e'*32)[0],403)
            self.assertEqual(post('/finish',self.payload()),(200,dict(ok=True,matched=True)))
            self.assertEqual(post('/finish',self.payload())[0],403)
