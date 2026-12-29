"""Synthetic named first-page transport. Never send requests or open a user database."""
import json,sys,subprocess
from pathlib import Path
from unittest.mock import patch
CASES=('alternating','single','one','two','three','short','self','anonymous','duplicate_owner','condition',
       'inner_replaced','outer_replaced','drain','price','silent_C','expired','no_date','cache','bad_date',
       'mix','conflict','short_both','lost_again','late_superset','torn')
def book(t,case,n,mode):
    rows=t.bids()[:20]
    for r in rows:r['price']+=4000
    q=rows[-1]
    # All 4 fifth orders cost 39.00. 81 extra 39.10 bids push one below row 100.
    count={'single':0,'two':82,'three':83}.get(case,81)
    if case=='mix' and n!=2:count=0
    rows.extend(dict(rows[0],id=k+1001,by=t.uid(k+1001),price=39100) for k in range(count))
    if case=='short':rows.remove(q)
    if case=='anonymous':q['by']=None
    if case=='duplicate_owner':q['by']=t.uid(34)
    if case=='condition':q['filters']=dict(float_min=.01,float_max=.02)
    if case=='short_both' and mode=='subset':rows.pop(15)
    # At every instant one title is short. On the outer reads the
    # missing cheapest order was beyond the first 100 anyway.
    if case=='alternating':
        if mode in ('subset','inner_repeat'):rows.pop(9)
        else:rows.remove(q)
    if case=='torn':
        if mode=='outer':rows.remove(q)
        else:rows.pop(9)
    if n==2:
        if mode=='inner_repeat':
            if case=='inner_replaced':q.update(id=887,by=t.uid(887))
            if case=='drain':q['filled']=4
            if case=='price':q['price']=16000
            if case=='conflict':q['by']=t.uid(888)
            if case=='lost_again':rows.remove(q)
        if mode=='repeat' and case=='outer_replaced':rows[9].update(id=889,by=t.uid(889))
        if mode=='repeat' and case=='late_superset':rows=rows[:20]
    return sorted(rows,key=lambda r:-r['price'])

def run(t,p,case):
    original=t.feed324.Feed.call
    advance=t.s.advance
    record={}
    calls=[[] for _ in range(4)]
    def capture(*args):
        track=advance(*args)
        if track:record.update(track.report)
        return track
    def call(feed,key,stage,params):
        page=original(feed,key,stage,params)
        n,ms=divmod(page.stamp[0]-t.T,60000)
        names=params['name']
        if not set(names)&set(t.w.NAMES):return page
        if params.get('own'):mode='own'
        elif params['skip']:mode='offset'
        elif len(names)==4:mode='repeat' if 'outer' in calls[n] else 'outer'
        else:mode='inner_repeat' if 'subset' in calls[n] else 'subset'
        calls[n].append(mode)
        if mode=='own':
            page[:]=[r for r in book(t,case,n,mode) if case=='self' and r['id']==35]
        else:
            data=[r for r in book(t,case,n,mode) if r['name'] in names]
            offset=params['skip']
            page[:]=data[offset:offset+100]
        if n==2 and mode=='inner_repeat':
            if case=='no_date':page.stamp=None
            if case=='cache':page.stamp=[t.T+n*60000+x for x in (18800,19000,18000)]
            if case=='bad_date':page.stamp[-1]-=60000
        if case=='expired' and n==2 and mode=='repeat':page.stamp[1]=t.T+n*60000+30001
        return page
    with patch.object(t.feed324.Feed,'call',call),patch.object(t.s,'advance',capture):
        d=p.run(t,case if case=='silent_C' else 'stable')
    assert not record['execution_verified'] and record['actual_ev_usd'] is None
    assert 'abcdef12-' not in json.dumps(record)
    d['focus_calls']=calls[2]
    d['bracket']=record.get('bracket_only')
    d['depth']=record.get('last_depth',{}).get('accounts')
    d['initial']=[x['clock'].get('primary_counts') for x in record['steps']]
    d['reference']=record.get('first')
    d['kind']=record['evidence']
    d['clock_B']=record['steps'][0]['clock'] if record['steps'] else None
    return d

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
        if case=='single':
            assert a[case]['mid_stress']==b[case]['mid_stress']==True
            assert a[case]['focus_calls']==b[case]['focus_calls']
        else:assert b[case]['mid_stress'] is None and b[case]['stress'] is None
    for case in ('one','two','three'):
        assert a[case]['state']=='head_limit_unknown' and b[case]['bracket']['stress']
    assert b['alternating']==b['one']
    assert b['alternating']['bracket']['single_response'] is False
    print(json.dumps(dict(synthetic_only=True,new_real_samples=0,cases=len(CASES),before=a,after=b),indent=2))
if __name__=='__worker__':
    import test_wax as t,runpy,types
    p=types.SimpleNamespace(**runpy.run_path(str(Path(__file__).with_name('bridge_probe.py'))))
    print(json.dumps({case:run(t,p,case) for case in CASES}))
elif __name__=='__main__':compare(sys.argv[1])
