"""Synthetic read-only transport and temporary journal. Compare two isolated packages."""
import json,subprocess,sys,zlib
from pathlib import Path
from unittest.mock import patch

CASES=('null','missing','integer','blank','unchanged','alias','replaced','spent','terms','price',
       'quantity','owner_flip','shape_flip','no_clock','time_limit','cache','bad_date','wrong_wear',
       'own','missing_mid','all_hidden','full','strict','opaque','empty','four','unknown_terms',
       'extra_order','partial','first_title','duplicate_opaque')
def book(t,case,n,mode):
    rows=t.bids()[:20]
    for r in rows:r['price']+=4000
    q=rows[4 if case=='first_title' else -1]
    if case=='strict':return rows
    inner=mode in ('single','single2')
    if case=='all_hidden' and not inner:
        for r in rows:r['by']=None
    elif not inner or case=='unchanged':
        q['by']=None
        if case=='missing':del q['by']
        if case=='integer':q['by']=8999000
        if case=='blank':q['by']=' '
        if case=='opaque':q['by']='unverified-569'
        if case=='shape_flip' and mode=='group2':del q['by']
    if case=='alias' and inner:q['by']=t.uid(34).upper()
    if case=='replaced' and inner:q.update(id=777,by=t.uid(777))
    if case=='owner_flip' and mode=='single2':q['by']=t.uid(99)
    if case=='spent' and mode=='single2':q['filled']=4
    if case=='quantity' and mode=='single2':q['filled']=1
    if case=='price' and mode=='group2':q['price']-=1
    if case=='terms' and inner:q['allow_trade_locked']=True
    if case=='wrong_wear':q['filters']={'float_min':.01,'float_max':.025}
    if case=='unknown_terms':q['filters']={'paint_seeds':[1]}
    if case=='full':rows.extend(dict(rows[0],id=1000+i,by=t.uid(1000+i),price=41000) for i in range(80))
    if case=='extra_order' and inner:
        q['by']=None
        rows.append(dict(q,id=779,by=t.uid(779)))
    if case=='partial':rows[9]['by']=None
    if case=='duplicate_opaque':rows[18]['by']=None
    if case=='four':rows.pop()
    if case=='empty' and inner:return []
    return sorted(rows,key=lambda x:-x['price'])
def run(t,p,case):
    original=t.feed324.Feed.call
    advance=t.s.advance
    record={}
    calls=[[] for _ in range(4)]
    def capture(*args):
        track=advance(*args)
        if track:
            record.update(track.report)
            with t.s.cue.read(args[0]) as db:
                for row, in db.execute("select packed from scan where kind='bids'"):
                    raw=zlib.decompress(row)
                    assert b'abcdef12' not in raw and b'unverified-569' not in raw
        return track
    def call(feed,key,stage,params):
        page=original(feed,key,stage,params)
        n,ms=divmod(page.stamp[0]-t.T,60000)
        names=params['name']
        if not set(names)&set(t.w.NAMES):return page
        if params.get('own'):mode='own'
        elif params['skip']:mode='offset'
        elif len(names)==4:mode='group2' if 'group' in calls[n] else 'group'
        else:mode='single2' if 'single' in calls[n] else 'single'
        calls[n].append(mode)
        rows=book(t,case,n,mode)
        if mode=='own':page[:]=[r for r in rows if case=='own' and r['id']==35]
        else:
            start=params['skip']
            page[:]=[r for r in rows if r['name'] in names][start:start+100]
        if mode=='single2':
            if case=='no_clock':page.stamp=None
            if case=='bad_date':page.stamp[2]-=60000
            if case=='cache':page.stamp=[t.T+n*60000+x for x in (18500,18900,18000)]
        if mode=='group2' and case=='time_limit':page.stamp[1]=t.T+n*60000+30001
        return page
    with patch.object(t.feed324.Feed,'call',call),patch.object(t.s,'advance',capture):
        d=p.run(t,'silent_B' if case=='missing_mid' else 'stable')
    assert not record['execution_verified'] and record['actual_ev_usd'] is None
    assert all(s not in json.dumps(record) for s in ('abcdef12','unverified-569','8999000'))
    return dict(state=d['state'],formal_lock=d['fixed'],stress=d['mid_stress'],
        accounts=record.get('closest_depth',{}).get('accounts'),calls=calls,
        checks=record.get('query_scope',[]))

def compare(old):
    here=Path(__file__).resolve()
    code="""import sys,runpy
from pathlib import Path
sys.path.insert(0,sys.argv[1])
import test_wax,bridge_probe
assert Path(test_wax.__file__).resolve().parent==Path(sys.argv[1])
runpy.run_path(sys.argv[2],run_name='__worker__')
"""
    def execute(base):
        return json.loads(subprocess.check_output([sys.executable,'-I','-B','-c',code,str(base),str(here)]))
    a,b=execute(Path(old).resolve()),execute(here.parent)
    for case in CASES:
        for k in ('state','formal_lock','stress','accounts'):
            assert a[case][k]==b[case][k],(case,k)
    print(json.dumps(dict(synthetic_only=True,real_samples=0,cases=len(CASES),before=a,after=b),indent=2))

if __name__=='__worker__':
    import test_wax as t,bridge_probe as p
    print(json.dumps({case:run(t,p,case) for case in CASES}))
elif __name__=='__main__':compare(sys.argv[1])
