"""Offline end-to-end checks. The actual old stream decoder and SQLite writer
see synthetic events only. No external requests, keys or pre-existing database.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from copy import deepcopy
import hashlib,sys,json,contextlib,io
from test_one import T,materials
from test_buyer import source
from resume import journal
import follow

def run(module,missing):
    lib=journal(module)
    feed=journal(module.with_name('stream316.py'))
    original=materials()
    for i,r in enumerate(original):r['id']=str(4000+i)
    for r in original[10:]:r['mills']=2730
    a,b,c,d=deepcopy(source('delta_prior'))
    with TemporaryDirectory() as name,patch.object(lib.time,'time',return_value=(T-70000)/1000) as clock:
        base=Path(name)
        w=lib.Journal(base,True,60)
        def batch(t,events):
            clock.return_value=(T+t)/1000
            w.batch(events)
        def scan(t,ask=True):
            rows=original[:10] if t<=0 else original
            data=dict(started=(T+t-2000)/1000,ended=(T+t)/1000,calls=2,
                      rows=rows,orders=[],coverage={},book={},known={},truncated={})
            batch(t+200,[dict(kind='asks' if ask else 'bids',ts=(T+t)/1000,data=data)])
        def pulse(t,until):
            batch(until,[dict(kind='traffic',seen=10,invalid=0,ts=(T+u)/1000) for u in range(t,until+1,5000)])
        def quotes(t,kind,rows):
            clock.return_value=(T+t)/1000
            events=[]
            for r in rows:
                raw=dict(game='csgo',name=r['name'],item_id=r['id'],delivery=r['delivery'],
                         price=r['mills'],float=r['wear'])
                if kind=='update' and missing and r['id']=='4011':del raw['float']
                events.append(feed._item(kind,raw,lib.NAMES))
            batch(t+10,events)
        try:
            scan(-58813);scan(-35000,False);pulse(-62000,-29000)
            now=[T-29000]
            def advance(_):
                assert now[0]==T-29000
                pulse(-27000,-500);scan(0);now[0]=T+400
            s=follow.Series(base/lib.DB,base/'Reports',lambda:now[0],advance,lambda:now[0]/1000)
            s.follow=True
            assert s.arm()['end']==T
            quotes(3000,'new',original[10:])
            now[0]=T+4800
            assert s.first(a)['again']
            scan(30000,False);pulse(3000,35000);now[0]=T+36000
            assert s.finish(b)['more']
            for n,frame in enumerate((c,d),1):
                t=n*60000
                pulse(t-22000,t-5000);quotes(t-4000,'update',original);pulse(t-1000,t-1000);scan(t);now[0]=T+t+400
                assert s.next_window()['more']
                scan(t+30000,False);pulse(t+3000,t+35000);now[0]=T+t+36000
                response=s.observe(frame)
                assert response['more']==(n==1),response
            d=json.loads(s.output.read_bytes());f=d['follow'];v=f['retained_window']
            assert f['stop_reason']=='D_observed'
            assert d['first_decision']['pressure_example']['support_plan']=='8+2'
            assert [r['matched_wear_ids'] for r in v['stages']]==[9 if missing else 10]*2
            q=v['same_orders_C_D']['direct']
            assert [q[k]['total'] for k in ('snapshot','ten_updates','if_uninterrupted')]==[0,0 if missing else 20,20]
            co=f['counter_flow']['same_orders_C_D']['direct']
            assert co['snapshot']['original_two_R_rises_by_product']==[0]*4
            assert co['ten_updates']['original_two_R_rises_by_product']==[0 if missing else 5]*4
            assert d['ev_usd'] is None and not d['confirmed_furnaces']
            assert all(r.key not in s.output.read_text(encoding='utf8') for r in s.locked)
            assert w.db.execute('pragma quick_check').fetchone()==('ok',)
        finally:w.close()
if __name__=='__main__':
    for path in sys.argv[1:]:
        module=Path(path).resolve()
        with contextlib.redirect_stdout(io.StringIO()):
            for missing in (False,True):run(module,missing)
        print('PASS synthetic pre-read 8+2 through stream._item, Journal.batch and SQLite C/D: 10 vs 9 fully matched IDs, changed order seats 20 vs 0. No market data. Writer SHA256',hashlib.sha256(module.read_bytes()).hexdigest())
