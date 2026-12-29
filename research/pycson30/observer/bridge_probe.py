"""Entirely synthetic transport, real discovery, screening, journal and desktop replay."""
import json,sys,subprocess,tempfile,zlib,struct
from pathlib import Path
from threading import Event
from unittest.mock import patch

CASES=('stable','documented','seed_lost','under','silent_B','silent_C','silent_D','up','down','locked','seed','paint_unknown',
       'manual','float','duplicate','stale','bad_date','overlap','expired','tape','tape_missing','tape_short','spent_C')
def scan(t,feed,n,at,case):
    tape=case.startswith('tape') and n==1
    def item(k):
        r=dict(name='StatTrak™ '+('UMP-45 | Neo-Noir (Well-Worn)' if k<4 else 'AUG | Death by Puppy (Field-Tested)'),
                    item_id=str(9000+k),float=round((.4 if k<4 else .16)+k*.00001,6),
                    price=3000 if k<8 else 2800,delivery='instant',paint_index=55,paint_seed=29)
        if case=='documented':del r['paint_seed']
        return r
    groups={}
    for k in range((9 if tape else 10) if n else 8):
        r=item(k)
        groups.setdefault(r['name'],dict(listings=[]))['listings'].append(r)
    def discover(stage,bulk=False,ids=None):
        if bulk:return groups
        return [item(int(i)-9000) for i in ids]
    with patch.object(type(feed),'_request',side_effect=discover):asks=feed._ask_sample()
    asks.update(started=(at-6000)/1000,ended=at/1000,calls=2)
    out=[dict(kind='asks',ts=at/1000,data=asks)]
    if tape:
        q=item(9)
        if case!='tape_short':q['float']=struct.unpack('f',struct.pack('f',q['float']))[0]
        event=dict(kind='new',ts=at/1000+1,id=q['item_id'],name=q['name'],mills=q['price'],
                   delivery=q['delivery'],wear=q['float'],paint=q['paint_index'])
        feed.watch.observe(event)
        out.append(event)
    calls=[]
    def transport(stage,params=None,ids=None):
        a=at+4000+4500*len(calls)
        stamp=[a,a+400,a//1000*1000]
        if ids is not None:
            calls.append('live')
            assert len(set(ids))==len(ids)<=10
            rows=[item(int(k)-9000) for k in ids]
            if case=='silent_'+'ABCD'[n] or (tape and case=='tape_missing'):
                rows.pop()
            if n==2:
                r=rows[-1]
                if case=='up':r['price']+=1
                if case=='down':r['price']-=1000
                if case=='locked':r['unlock_at']='2027-01-11T00:00:00Z'
                if case=='seed_lost':del r['paint_seed']
                if case=='seed':r['paint_seed']+=1
                if case=='paint_unknown':del r['paint_index']
                if case=='manual':r['delivery']='manual'
                if case=='float':r['float']+=.00001
                if case=='duplicate':rows.append(dict(r,price=0))
                if case=='stale':stamp=None
                if case=='bad_date':stamp[-1]-=60000
                if case=='overlap':stamp[1]=at+16500
        else:
            own=params.get('own')
            head=t.w.NAMES[0] in params['name'] and not own
            second=head and 'public' in calls
            calls.append('public' if head else 'own' if own else 'other')
            rows=t.bids()[:20] if head else []
            for r in rows:r['price']+=4000
            if case=='under' and head:rows.pop()
            if second and n==2:
                if case=='spent_C':rows[-1]['filled']=4
                if case=='expired':stamp[1]=at+30001
        page=t.c.TimedPage(rows)
        page.stamp=stamp
        return page
    with patch.object(type(feed),'_request',side_effect=transport):bids=feed._bid_sample()
    end=at+4400+4500*(len(calls)-1)
    if case=='expired' and n==2:end=max(end,at+31000)
    bids.update(started=(at+3000)/1000,ended=end/1000,calls=len(calls))
    out.append(dict(kind='bids',ts=end/1000,data=bids))
    return out,calls

def run(t,case):
    calls=[]
    with tempfile.TemporaryDirectory() as root,patch.object(t.j.time,'time',return_value=(t.T-8000)/1000) as now:
        path=Path(root)/t.j.DB
        db=t.j.Journal(Path(root),True,60)
        track=None
        feed=t.follow325.Session().Feed('fixture',Event())
        try:
            for n in range(4):
                at=t.T+60000*n
                events,req=scan(t,feed,n,at,case)
                calls.append(req)
                events.extend(dict(kind='traffic',ts=(at+i)/1000,invalid=0,seen=1)
                              for i in range(-6000,54000,5000))
                now.return_value=(at+53000)/1000
                db.batch(sorted(events,key=lambda v:v['ts']))
                track=t.s.advance(path,track,at+53000)
            rep=json.loads(track.file.read_text(encoding='utf8'))
            assert rep==track.report
            with t.s.cue.read(path) as conn:
                for row, in conn.execute("select packed from scan where kind='bids'"):
                    payload=zlib.decompress(row)
                    assert b'abcdef12-' not in payload and b'"9009"' not in payload
                    mid=json.loads(payload)['wax_window'].get('bridge')
                    if mid:assert all(t.s.v.alias(k) for k in mid['asked'])
        finally:db.close()
    st=rep['steps']
    assert rep['confirmed_furnaces']==0 and not rep['execution_verified'] and rep['actual_ev_usd'] is None
    return dict(state=rep['status'],stress=rep['stress_chain'],mid_stress=rep.get('midpoint_stress_chain'),
                fixed=rep.get('first'),calls_C=calls[2],
                ms=[x['clock'].get('repeat_span_ms') for x in st],
                original=[x['original'] for x in st],mid=[x.get('midpoint') for x in st],
                accounts=[x.get('repeated_depth',{}).get('accounts') for x in st],
                stress234=[(x.get('no_app') or {}).get('stress234') for x in st])
def compare(old):
    here=Path(__file__).resolve()
    code="""import sys,runpy
from pathlib import Path
sys.path.insert(0,sys.argv[1])
import test_wax
assert Path(test_wax.__file__).resolve().parent==Path(sys.argv[1])
runpy.run_path(sys.argv[2],run_name='__worker__')
"""
    def execute(base):
        return json.loads(subprocess.check_output([sys.executable,'-I','-B','-c',code,str(base),str(here)]))
    a,b=execute(Path(old).resolve()),execute(here.parent)
    for case in CASES:
        if case=='tape_short':
            assert a[case]['state']=='original_lost' and b[case]['mid_stress']
            assert b[case]['fixed']==b['tape']['fixed']
            continue
        assert a[case]['fixed']==b[case]['fixed'],case
        if case in ('stable','down','tape','documented'):
            assert b[case]['mid_stress'] and b[case]['stress234']==a[case]['stress234']
        elif case not in ('under','spent_C','expired'):
            assert a[case]['stress'] and b[case]['mid_stress'] is None,case
    print(json.dumps(dict(kind='synthetic_only',cases=len(CASES),old=a,new=b),indent=2))
if __name__=='__worker__':
    import test_wax as t
    print(json.dumps({case:run(t,case) for case in CASES}))
elif __name__=='__main__':compare(sys.argv[1])
