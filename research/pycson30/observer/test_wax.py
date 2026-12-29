"""Constructed source traffic only. Real desktop parsers, journal, workers and recovery."""
import io,json,sqlite3,unittest,tempfile,zlib,time,hashlib,zipfile
from copy import deepcopy
from email.utils import formatdate
from threading import Event
from pathlib import Path
from fractions import Fraction as F
from unittest.mock import patch,Mock
import collector as c,follow325,feed324,journal316 as j,waxwire as w,waxscan as s
from waxscan import BASE
T=1798400000000
def uid(n):return 'abcdef12-aaaa-4444-bbbb-%012x'%n

def bids(mode='ordinary',round=1):
    rows=[]
    for i,n in enumerate(w.NAMES):
        for k in range(5):
            o=10*i+k+1
            r=dict(game='csgo',id=o,name=n,price=(39-k)*1000,by=uid(o),
                   amount=4,filled=3,filters=None,allow_trade_locked=False)
            if i==3 and k==4:
                r['filters']=dict(float_min=.19,float_max=.21)
                if round==2:
                    if mode=='lose':r['by']=None
                    if mode=='bad_wear':r['filters']=dict(float_min=.22)
                    if mode=='collapse':r['price']=12000
                    if mode=='merge':r['by']=uid(o-1).upper()
                    if mode=='new_owner':r['by']=uid(905)
                    if mode=='spent':r['filled']=4
                    if mode=='special':r['filters']=dict(paint_seeds=[314])
                    if mode=='new_id':r['id']=701
            rows.append(r)
    rows.extend([dict(rows[-1],id=101,price=120000,filters={'float_max':.18}),
                 dict(rows[-1],id=102,price=98000,by=None,filters=None),
                 dict(rows[-1],id=103,price=99000,by=uid(89),filters=None),
                 dict(rows[-1],id=104,price=34000,by=uid(34).upper(),filters=None),
                 dict(rows[-1],id=105,price=99999,by=uid(90),filters={'stickers':[{'id':3}]})])
    return rows

def sample(t,mode='ordinary',rnd=1,base=False):
    # 3 groups, the first is the target group. Later groups have other products.
    calls=[]
    feed=feed324.Feed('fixture',Event()) if base else follow325.Session().Feed('fixture',Event())
    book=bids(mode,rnd)
    # Fixed outside orders independent of the chosen partition.
    book += [dict(book[0],name=feed324.OUTPUTS[h],id=200+h) for h in (15,30)]
    def fake(stage,params):
        group=params['name']
        own=bool(params.get('own'))
        batch=[x for x in book if x['name'] in group]
        if own:batch=[x for x in batch if x['id']==103]
        a=t+4000+len(calls)*4500
        calls.append((own,group[0],params['skip']))
        result=c.TimedPage(batch)
        result.stamp=[a,a+400,a//1000*1000]
        if rnd==2 and mode=='missing_clock':result.stamp=None
        if rnd==2 and mode=='stale':result.stamp[2]-=60000
        return result
    with patch.object(type(feed),'_request',side_effect=fake):
        d=feed._bid_sample()
    d.update(started=(t+3000)/1000,ended=(t+27000)/1000,calls=len(calls))
    return d,calls

def trial(mode='ordinary',trace=False):
    with tempfile.TemporaryDirectory() as d:
        folder=Path(d)
        path=folder/j.DB
        db=j.Journal(folder,True,60)
        track=None
        try:
            for r in range(4):
                t=T+60000*r
                stuff=[dict(name='StatTrak™ '+('UMP-45 | Neo-Noir (Well-Worn)' if k<4 else 'AUG | Death by Puppy (Field-Tested)'),
                         id=str(9000+k),wear=(.4 if k<4 else .16)+k*.00001,
                         mills=3000 if k<8 else 2800,delivery='instant',paint=55,seed=29) for k in range(10)]
                if r==0:stuff=stuff[:9 if mode=='nine' else 8]
                if r==2:
                    if mode=='replaced':stuff[-1]['id']='9999'
                    if mode=='up':stuff[-1]['mills']+=1
                    if mode=='down':stuff[-1]['mills']-=900
                captured,_=sample(t,mode,r)
                if mode=='legacy':captured.pop('wax_window')
                traffic=[dict(kind='traffic',ts=(t+k)/1000,invalid=0,seen=1) for k in range(-2000,58000,5000)]
                if r==2 and mode=='gap':traffic=traffic[5:]
                if r==1 and mode=='vanish':
                    traffic.append(dict(stuff[0],ts=(t+5000)/1000,kind='removed'))
                if r==2 and mode=='transient':
                    traffic.append(dict(stuff[0],mills=3100,ts=(t-7000)/1000,kind='update'))
                if r==1 and mode=='missing':continue
                db.batch([dict(kind='asks',ts=t/1000,data=dict(started=(t-2000)/1000,
                          ended=t/1000,rows=stuff,coverage={},calls=2)),*traffic,
                          dict(kind='bids',ts=(t+27000)/1000,data=captured)])
                db.db.execute('update session set heartbeat_ms=? where sid=1',(t+39900,))
                db.db.commit()
                before=db.db.total_changes
                track=s.advance(path,track,t+40000)
                seen=track.report['seen']
                track=s.advance(path,track,t+41000)
                assert track.report['seen']==seen and db.db.total_changes==before
                if trace:print(r,track.report['status'])
            if mode=='legacy':
                assert not list(folder.glob('Reports/wax_focus*'))
                return {'status':'no_page_evidence'}
            rep=json.loads(track.file.read_text(encoding='utf8'))
            if mode=='ordinary':
                with patch.object(j.time,'time',return_value=(T+300000)/1000):
                    summary=j.export(folder)
                obj=json.loads(summary.read_text(encoding='utf8'))
                assert 'buyer327' in obj['last_24h']
                assert s.advance(path,None,t+80000) is None
                with zipfile.ZipFile(next(folder.glob('Reports/research316_*.zip'))) as archive:
                    assert b'wax_window' not in archive.read('scans.jsonl')
            assert rep==track.report
            for packed, in db.db.execute("select packed from scan where kind='bids'"):
                assert b'abcdef12-aaaa-' not in zlib.decompress(packed)
            assert uid(1) not in str(rep) and db.alias('buyer',uid(1)).hex() not in str(rep)
        finally:db.close()
        return rep

class Validate(unittest.TestCase):
    def test_same_request_budget(self):
        a,x=sample(T,base=True)
        b,y=sample(T)
        self.assertEqual(len(x),len(y))
        self.assertEqual(y[0],y[2])
        self.assertFalse(y[2][0])
        self.assertEqual(len(y),6)
        self.assertTrue(y[1][0])
        self.assertFalse(x[1][0])
        more=b.pop('wax_window')
        self.assertEqual(a,b)
        self.assertEqual(more['raw'][3]['condition_unknown'],1)
        self.assertEqual(more['raw'][3]['self'],1)
        self.assertEqual(more['raw'][3]['owner_unverified'],1)
        self.assertEqual(more['raw'][3]['identified_wear'],2)
        self.assertEqual(a['buyer_trace327']['conditional'],2) # sticker is classified as invalid
        self.assertEqual(len(a['known'][w.NAMES[-1]]),5) # old mixed-case spelling
    def test_transport(self):
        for age,date,valid in [(None,formatdate(T/1000,usegmt=True),True),('0','bad',False),('10',formatdate(T/1000,usegmt=True),False)]:
            resp=Mock(status=200)
            resp.getheader.side_effect=lambda k,*args:date if k=='Date' else age
            resp.read.return_value=json.dumps(dict(success=True,orders=bids())).encode()
            with patch.object(c.http.client,'HTTPSConnection') as client:
                client.return_value.getresponse.return_value=resp
                pg=c.request_once('fixture',dict(name=[w.NAMES[0]]))
                self.assertEqual(pg,bids())
                self.assertIsNotNone(client.return_value.close.call_args)
                self.assertEqual(pg.stamp is not None,valid)
    def test_repeated_page_and_malformed(self):
        pages=sample(T)[0]['wax_window']['pages']
        with self.assertRaises(s.Skip):s.timing(pages[:1],T,T+30000,T)
        with self.assertRaises(s.Skip):s.timing(pages*2,T,T+30000,T)
        with self.assertRaises(s.Skip):s.timing(pages[::-1],T,T+30000,T)
        book=bids()[0]
        cts=w.collect([], [dict(book,id=i+1,by=x) for i,x in enumerate([None,' ',1,False])]+
            [{k:v for k,v in book.items() if k!='by'}],set())['raw'][0]
        for x in ['null','blank','integer','other','missing']:
            self.assertEqual(cts['by_'+x],1)
            self.assertEqual(cts['eligible_by_'+x],1)
    def test_resubmitted_order_does_not_change_price(self):
        tag='1'*32
        rows=[[0,format(i,'032x'),tag,p,1,None,False] for i,p in enumerate((18000,20000,17000))]
        q=s.ladder(s.prepare(rows),F('.4'))
        self.assertEqual([x[0] for x in q[0]],[20000])
        self.assertEqual(s.shortage(q),19)
        with self.assertRaises(ValueError):s.prepare(rows+rows)
    def test_rate_matches_legacy(self):
        import fit317
        prices=[(p,str(h),str(h)) for h,p in enumerate((39000,38000,37000,36000,35000))]
        net=fit317.proceeds(fit317.ST,{n:[x[0]/1000 for x in prices] for n in w.NAMES})
        line=s.calc([prices]*4,4,29600,2)
        for price,p in zip(line['net234'],net[w.NAMES[0]],strict=True):
            self.assertAlmostEqual(price,p-fit317.old._bill(29600),places=5)
    def test_clock(self):
        pages=sample(T)[0]['wax_window']['pages']
        for a,z,allowed in [(1000,8800,False),(1001,8800,True),(4000,30000,True),(4000,30001,False)]:
            pp=deepcopy(pages)
            pp[0][1][0]=T+a
            pp[-1][1][1]=T+z
            try:s.timing(pp,T,T+33000,T)
            except s.Skip:ok=False
            else:ok=True
            self.assertEqual(ok,allowed)
    def test_side_effect_free(self):
        r=trial()
        self.assertEqual(r['status'],'D_observed')
        self.assertEqual(r['first']['retained'],8)
        self.assertEqual(r['first']['face_mills'],29600)
        self.assertEqual(r['steps'][0]['depth']['plain_accounts'],[5,5,5,4])
        self.assertEqual(r['steps'][0]['depth']['accounts'],[5]*4)
        self.assertTrue(r['steps'][0]['with_app']['stress_line'])
        self.assertFalse(r['stress_chain'])
        self.assertEqual([q['original'] for q in r['steps']],[10]*3)
        self.assertFalse(r['expiry_known'])
        self.assertIsNone(r['actual_ev_usd'])
    def test_legacy(self):self.assertEqual(trial('legacy')['status'],'no_page_evidence')
    def test_cannot_replace(self):
        for m in ('vanish','transient','replaced','up'):
            with self.subTest(mode=m):
                r=trial(m)
                self.assertEqual(r['status'],'original_lost')
                self.assertEqual(r['steps'][-1]['original'],9)
                self.assertIsNone(r['steps'][-1]['no_app'])
                self.assertIsNone(r['stress_chain'])
        self.assertEqual(trial('nine')['first']['retained'],9)
        r=trial('down')
        self.assertEqual(r['steps'][1]['no_app'],r['steps'][0]['no_app'])
    def test_recheck(self):
        for m in ('lose','spent','bad_wear','special'):
            with self.subTest(mode=m):
                r=trial(m)
                self.assertEqual(r['status'],'fixed_wear_depth_short')
                self.assertEqual(len(r['steps']),2)
                self.assertIsNone(r['stage_chain'])
        for m in ('merge','new_owner'):
            self.assertEqual(trial(m)['status'],'order_binding_conflict')
        r=trial('collapse')
        self.assertEqual(r['status'],'D_observed')
        self.assertLess(r['steps'][1]['no_app']['net234'][2],r['steps'][0]['no_app']['net234'][2])
        r=trial('new_id')
        self.assertEqual(r['steps'][1]['same_order_owner_and_same_owner'][-1],[4,5])
    def test_clock_error(self):
        for m,why in [('gap','traffic_gap'),('missing_clock','clock_or_cache_unknown'),('stale','date_mismatch')]:
            with self.subTest(mode=m):
                r=trial(m)
                self.assertEqual(r['status'],why)
                self.assertEqual(len(r['steps']),1)
    def test_bad_identifiers(self):
        for u in (None,'', '   ',123,False,[],{},'bad',uid(2)+' ','00000000-0000-0000-0000-000000000000'):
            r=dict(bids()[0],by=u)
            self.assertFalse(w.collect([], [r],set())['rows'])
        self.assertEqual(w.owner(uid(1)),w.owner(uid(1).upper()))
        for opts in [dict(amount=True),dict(filled=-1),dict(amount=251),dict(price=0),
                     dict(filters={}),dict(extra_condition=True),dict(allow_trade_locked=None)]:
            self.assertFalse(w.collect([], [dict(bids()[0],**opts)],set())['rows'])
    def test_bounds(self):
        for i in range(4):
            lo,hi=s.TRANS[i]
            row=[i,'1'*32,'2'*32,30000,1,[.19,.21],True]
            seg=s.prepare([row])
            if not seg:continue
            a,b=seg[0][4]
            self.assertEqual(len(s.ladder(seg,a)[i]),1)
            self.assertEqual(len(s.ladder(seg,b)[i]),0)
            self.assertGreaterEqual(lo+hi*a,F('.1905'))
            self.assertLessEqual(lo+hi*b,F('.2095'))
if __name__=='__main__':unittest.main()
