"""Two implementations run in separate interpreters, each with its own temp journal.
All inputs are generated, including clocks, owners, market orders and prices.
"""
import json, sys, subprocess, hashlib, tempfile
from pathlib import Path
from unittest.mock import patch
from threading import Event

def events(t,case,round_index,public_index):
    rows=t.bids()[:20]
    for item in rows:item['price']+=4000
    if case=='torn':
        # 100 rows at time 1, no fifth FAMAS bid. At time 2 a fifth
        # Glock account leaves before the new FAMAS order arrives.
        base=rows[:19]+[dict(rows[0],id=1200+j,price=38500) for j in range(81)]
        if public_index:
            base=[r for r in base if r['id']!=5]
            base.extend([dict(rows[0],id=2001,price=38500),dict(rows[-1],price=38000)])
        rows=base
    if case=='crowded':
        # 100 nonfocus orders ahead of all four. Noise only in the older first group.
        rows+=[dict(rows[0],id=800+i,price=70000,name=t.feed324.OUTPUTS[1]) for i in range(100)]
    if case=='full':
        rows+=[dict(rows[0],id=800+i,price=12000) for i in range(90)]
    if case=='drop_B' and round_index==1 and public_index:rows[-1]['price']=16000
    if case=='raise_B' and round_index==1 and public_index:rows[-1]['price']=89000
    if case=='new_B' and round_index==1 and public_index:rows[-1]['id']=709
    if round_index==2 and public_index:
        r=rows[-1]
        if case=='drop_C':r['price']=16000
        if case=='replace_C':r.update(by=t.uid(88),id=803)
        if case=='spent_C':r['filled']=r['amount']
        if case=='change_C':r['filters']={'float_max':.22}
        if case=='lock_C':r['allow_trade_locked']=True
        if case=='rebind_C':r['by']=t.uid(88)
        if case=='anonymous_C':r['by']=None
    if case=='fallback':
        rows.append(dict(rows[-1],price=36500,id=510))
        if round_index==2 and public_index:rows.pop(-2)
    if case=='under':rows.pop(-1)
    if case=='unrelated':
        rows.extend(dict(rows[0],id=1000+i,by=t.uid(889),price=70000,
                  name=t.feed324.OUTPUTS[1]) for i in range(502))
    return sorted(rows,key=lambda r:(-r['price'],r['id']))

def stimulus(t,case,round_index,now):
    calls=[]
    feed=t.follow325.Session().Feed('fixture',Event())
    def transport(stage,params):
        names=params['name']
        own=bool(params.get('own'))
        # At 6 s the first buyer can disappear. The incoming bid arrives at 7 s.
        a=now+4000+4500*len(calls)
        calls.append((own,names,params['skip']))
        reads=int(a-now>=7000)
        all_orders=events(t,case,round_index,reads)
        # Only these two unrelated titles outside the original focus group.
        all_orders.extend(dict(all_orders[0],id=3000+h,name=t.feed324.OUTPUTS[h],price=30000)
                          for h in (15,30))
        selected=[] if own else [r for r in all_orders if r['name'] in names]
        k=params['skip']
        page=t.c.TimedPage(selected[k:k+100])
        page.stamp=[a,a+400,a//1000*1000]
        if not own and reads and t.w.NAMES[0] in names and round_index==1:
            if case=='cache_B':page.stamp[2]=now+4000
            if case=='clock_B':page.stamp=None
        return page
    with patch.object(type(feed),'_request',side_effect=transport):data=feed._bid_sample()
    finish=now+4000+(len(calls)-1)*4500+400
    data.update(started=(now+3000)/1000,ended=finish/1000,calls=len(calls))
    return data,calls

CASES=('stable','torn','crowded','full','under','new_B','drop_B','raise_B','drop_C','replace_C',
       'spent_C','change_C','anonymous_C','rebind_C','lock_C','cache_B','clock_B','fallback','unrelated','removed_between')
def run(t,case):
    calls=[]
    with tempfile.TemporaryDirectory() as directory:
        path=Path(directory)/t.j.DB
        track=None
        with patch.object(t.j.time,'time',return_value=(t.T-5000)/1000) as now:
            db=t.j.Journal(Path(directory),True,60)
            try:
                for n in range(4):
                    at=t.T+n*60000
                    data,req=stimulus(t,case,n,at)
                    calls.append(len(req))
                    lots=[dict(name='StatTrak™ '+('UMP-45 | Neo-Noir (Well-Worn)' if k<4 else 'AUG | Death by Puppy (Field-Tested)'),
                         id=str(9000+k),wear=round((.4 if k<4 else .16)+k*.00001,6),
                         mills=3000 if k<8 else 2800,delivery='instant',paint=55,seed=29)
                         for k in range(10 if n else 8)]
                    events=[dict(kind='asks',ts=at/1000,data=dict(started=(at-2000)/1000,ended=at/1000,
                                rows=lots,coverage={},calls=2)),dict(kind='bids',ts=data['ended'],data=data)]
                    events.extend(dict(kind='traffic',ts=(at+i)/1000,invalid=0,seen=1) for i in range(-2000,58000,5000))
                    if case=='removed_between' and n==1:
                        events.append(dict(lots[0],ts=(at+11000)/1000,kind='removed'))
                    now.return_value=(at+57000)/1000
                    db.batch(sorted(events,key=lambda v:v['ts']))
                    track=t.s.advance(path,track,at+57000)
                now.return_value+=14
                db.batch([dict(kind='traffic',ts=now.return_value,invalid=0,seen=1)])
                track=t.s.advance(path,track,at+71000)
                r=json.loads(track.file.read_text(encoding='utf8'))
                assert track.report==r
            finally:db.close()
    st=r['steps']
    return dict(state=r['status'],grade=r['stress_chain'],request_counts=calls,
        focus_ms=[q['clock'].get('repeat_span_ms',q['clock']['group_span_ms']) for q in st],
        full_ms=[q['clock']['all_batches_ms'] for q in st],
        first=r.get('first'),best_counts=r.get('closest_depth',{}).get('accounts'),
        locked_count=[q['original'] for q in st],same=[q.get('repeated_depth',{}).get('accounts') for q in st],
        second=[q.get('second_depth',{}).get('accounts') for q in st],
        stressed=[(q.get('no_app') or {}).get('stress234') for q in st],
        observation_only=r['actual_ev_usd'] is None and not r['execution_verified'] and r['confirmed_furnaces']==0)
def compare(old):
    here=Path(__file__).resolve()
    def execute(base):
        code="""import sys,runpy
from pathlib import Path
sys.path.insert(0,sys.argv[1])
import test_wax
assert Path(test_wax.__file__).resolve().parent==Path(sys.argv[1])
runpy.run_path(sys.argv[2],run_name='__worker__')
"""
        return json.loads(subprocess.check_output([sys.executable,'-I','-B','-c',code,str(base),str(here)]))
    before=execute(Path(old).resolve())
    after=execute(here.parent)
    for c in CASES:
        assert before[c]['observation_only'] and after[c]['observation_only']
    assert before['torn']['grade'] and after['torn']['first'] is None
    assert after['stable']['grade'] and after['full']['grade']
    assert after['drop_C']['first']==after['stable']['first']==after['new_B']['first']
    assert after['drop_C']['grade'] is False and before['drop_C']['grade'] is True
    assert after['new_B']['state']=='same_order_depth_short'
    assert before['unrelated']['state']=='outside_30s' and after['unrelated']['grade']
    assert before['removed_between']['locked_count']==[10,9] and after['removed_between']['locked_count']==[9]
    return dict(synthetic=True,live_windows=0,previous=before,paired=after,
        input_generator_sha256=hashlib.sha256(here.read_bytes()).hexdigest())
if __name__=='__worker__':
    import test_wax as t
    print(json.dumps({k:run(t,k) for k in CASES}))
elif __name__=='__main__':print(json.dumps(compare(sys.argv[1]),indent=2,sort_keys=True))
