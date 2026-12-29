"""Synthetic query-width experiment. No network. Uses real meter and a temp journal."""
import json,sys,time,tempfile,hashlib,subprocess
from pathlib import Path
from threading import Event
from unittest.mock import patch
from collections import Counter

CASES=('steady','alternating','other_drop','other_lost','duplicate','binding','target_high',
       'mid_lost','full','unknown_price','strict','clock')
def market(t,case,phase):
    rows=t.bids()[:20]
    for r in rows:r['price']+=4000
    inside=phase in ('single','single2')
    if case=='alternating':
        # Exactly one CS20 product lacks its high fifth bid at all times.
        rows[14 if inside else 19]['price']=19000
    if phase=='group2':
        if case=='other_drop':rows[14]['price']=19000
        if case=='other_lost':rows.pop(14)
        if case=='duplicate':rows[14]['by']=t.uid(14)
        if case=='binding':rows[14]['by']=t.uid(88)
    if not inside and case!='strict':rows[-1]['by']=None
    if case=='target_high' and not inside:rows[-1]['price']=56000
    if case=='full':rows.extend(dict(rows[0],id=500+i,by=t.uid(500+i),price=41000) for i in range(80))
    if case=='unknown_price' and phase=='group2':rows[0]['price']=None
    return sorted(rows,key=lambda r:-(r['price'] or 0))

def live_path(t,p,q,case):
    def change(t,_,n,mode):return market(t,case,mode)
    with patch.object(q,'book',change):
        return q.run(t,p,{'mid_lost':'missing_mid','clock':'time_limit'}.get(case,'null'))

def run(t,p,case,route,lag):
    import feed316 as base,scope_budget as meter
    s=t.s
    with tempfile.TemporaryDirectory() as tmp,patch.object(t.j.time,'time',return_value=(t.T-8000)/1000) as now:
        db=t.j.Journal(Path(tmp),True,60)
        try:
            src=t.follow325.Session().Feed('fixture',Event())
            for n in (0,1):
                at=t.T+n*60000
                events,_=p.scan(t,src,n,at,'stable')
                events.extend(dict(kind='traffic',ts=(at+j)/1000,invalid=0,seen=1) for j in range(-6000,54000,5000))
                now.return_value=(at+53000)/1000
                db.batch(sorted(events,key=lambda v:v['ts']))
            # Only A/B materials and synthetic health events used below.
            pin=s.cue.Pin(3,db.sid,at,s.cue.material_hash(db.db,3)[1])
            return measure(t,db,pin,case,route,lag,base,meter)
        finally:db.close()

def measure(t,db,pin,case,route,lag,base,meter):
    import ten
    s=t.s
    at=pin.end
    clock=meter.Clock()
    seen=[]
    feed=t.follow325.Session().Feed('fixture',clock)
    feed._deadline=180
    feed._pages=Counter()
    feed.focus_pages=None
    names=list(t.w.NAMES)
    schedule=[]
    def request(key,params,ids,lookup):
        if params is None and ids is None:return []
        a=at+clock.ms
        clock.ms+=lag
        if ids is not None:
            phase='material'
            rows=[]
            for ident in ids:
                k=int(ident)-9000
                if case=='mid_lost' and k==9:continue
                rows.append(dict(name=material_name(k),item_id=ident,float=round((.4 if k<4 else .16)+k*.00001,6),
                   price=3000 if k<8 else 2800,delivery='instant',paint_index=55,paint_seed=29))
        else:
            phase=params['phase']
            rows=[] if phase=='self' else [r for r in market(t,case,phase) if r['name'] in params['name']]
            seen.append((params['name'],rows))
        out=t.c.TimedPage(rows)
        out.stamp=[a,at+clock.ms,a//1000*1000]
        schedule.append([phase,a-at,clock.ms])
        return out
    def material_name(k):
        return 'StatTrak™ '+('UMP-45 | Neo-Noir (Well-Worn)' if k<4 else 'AUG | Death by Puppy (Field-Tested)')
    def read(phase,which):
        # phase is an offline fixture selector, not an HTTP field.
        page=feed.call('fixture',phase,dict(phase=phase,name=which,skip=0,own=int(phase=='self')))
        return page
    def view(page):
        v=t.w.collect([(False,page.stamp,len(page))],page,own)
        return t.w._sealed(v,db.alias)
    with patch.object(base,'time',clock),patch.object(base.wx,'request_once',request):
        feed._request('end of asks')
        if route=='pilot_1_3':
            pilot=read('pilot',names)
            assert t.w.short(t.w.collect([],pilot,set()))==[3]
        outer=names if route=='overlap_1_4' else names[:3]
        left=read('group',outer)
        mine=read('self',names)
        own={r['id'] for r in mine}
        first=view(left)
        first['pages'].append((True,mine.stamp,len(mine)))
        if route=='overlap_1_4':assert t.w.short(first)==[3]
        inner=view(read('single',names[3:]))
        targets={str(9000+k):dict(name=material_name(k)) for k in range(10)}
        mid=feed.midpoint(targets,{},left.stamp[0]-1001)
        wrap=dict(first,basis='focus_head_pair',repeat=None,bridge=mid,rows=[])
        bridge=t.w.seal(wrap,db.alias,db.code)['bridge']
        other=view(read('single2',names[3:]))
        last=view(read('group2',outer))
    result=dict(route=route,lag_ms=lag,span_ms=clock.ms,schedule=schedule,
       observed_digest=hashlib.sha256(json.dumps(seen,sort_keys=True).encode()).hexdigest(),
       simultaneous_proven=False,real_samples=0)
    try:
        end=at+clock.ms
        ts=s.timing(first['pages'],at,end,at)
        before=s.restrict_view(first,inner,[3],ts)
        pool=ten.material(db.db,pin,ts['cut'])[0]
        picked=s.choose(pool,s.prepare(before['rows']),time.perf_counter()+.8)
        assert picked and len(picked)==10
        ts,after=s.subset_confirm(ts,dict(split=dict(indices=[3],after=other),bridge=bridge,repeat=last),end)
        s.health(db.db,pin.sid,pin.end,ts['last'])
        same=ten.survived(db.db,pin,ts['cut'],ts['last'],picked)['not_invalidated']
        live=s.midpoint(db.db,pin,ts,bridge,picked,{})['original_ok']
        result.update(original_ok=live,tape_ok=same)
        if live!=10 or same!=10:raise s.Skip('original_unverified')
        x=sum(r.wear for r in picked)/10
        books=s.ladder(s.prepare(s.match(before['rows'],after['rows'])),x)
        result.update(status='segmented_pressure_only',counts=list(map(len,books)),
            gallery=sum(r.family==0 for r in picked),face_mills=sum(r.cost for r in picked))
        for sale in (6,2):
            calc=s.calc(books,result['gallery'],result['face_mills'],sale)
            result['fee'+str(sale)]=calc and calc['stress234']
    except s.Skip as exc:result['status']=str(exc)
    return result

def compare(old):
    here=Path(__file__).resolve()
    code="""import sys,runpy
from pathlib import Path
sys.path.insert(0,sys.argv[1])
import test_wax,bridge_probe,scope_probe
assert Path(scope_probe.__file__).resolve().parent==Path(sys.argv[1])
runpy.run_path(sys.argv[2],run_name='__worker__')
"""
    def execute(base):
        return json.loads(subprocess.check_output([sys.executable,'-I','-B','-c',code,str(base),str(here)]))
    a,b=execute(Path(old).resolve()),execute(here.parent)
    added={}
    for case in CASES:
        added[case]=[r.pop('outer_veto',None) for r in b[case]['checks']]
        assert a[case]==b[case],case
    import test_wax as t,bridge_probe as p
    records=[run(t,p,c,r,lag) for c,r,lag in MATRIX]
    print(json.dumps(dict(synthetic_only=True,real_samples=0,cases=len(CASES),
       unchanged=a,additional=added,experiments=[dict(scenario=k[0],**v) for k,v in zip(MATRIX,records)]),indent=2))

MATRIX=[(case,route,400) for case in ('steady','alternating','mid_lost')
        for route in ('preset_1_3','pilot_1_3','overlap_1_4')]+[
        ('steady','pilot_1_3',285),('steady','pilot_1_3',286),
        ('steady','preset_1_3',1000),('steady','preset_1_3',1001)]
if __name__=='__worker__':
    import test_wax as t,bridge_probe as p,scope_probe as q
    print(json.dumps({c:live_path(t,p,q,c) for c in CASES}))
elif __name__=='__main__':compare(sys.argv[1])
