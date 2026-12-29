"""Synthetic, isolated, no real owners, credentials, or external calls."""
import json,subprocess,sys
from pathlib import Path
from unittest.mock import patch

CASES=('standard','compact','same_compact','padded','digits','opaque','order_pseudonym',
       'echo','missing','null','blank','integer','placeholder','unknown_field','changed','new_order',
       'quantity','inactive','terms','unsupported','wrong_band','price_only','second_clock',
       'mid_missing','mid_rise','own','all_opaque','two_orders','shared_products','spelling','allow_change','partial_fill','strict_after','strict_then_short')
def mutate(t,case,n,second,page):
    q=page[-1]
    if case=='standard' or case=='strict_after' and n>=2 or case=='strict_then_short' and n!=2:return
    q['by']='symbol-ZZ355X'
    if case=='compact':q['by']=t.uid(35).replace('-','')
    if case=='same_compact':q['by']=t.uid(34).upper().replace('-','')
    if case=='padded':q['by']=' '+t.uid(35)+' '
    if case=='digits':q['by']='99717182732'
    if case=='order_pseudonym':q['by']='order-'+str(q['id']).zfill(9)
    if case=='echo':q.update(id=7654321,by='7654321')
    if case=='missing':del q['by']
    if case=='null':q['by']=None
    if case=='blank':q['by']=' '
    if case=='integer':q['by']=99717182732
    if case=='placeholder':q['by']='anonymous'
    if case=='unknown_field':q['extra']=1
    if case=='inactive':q['filled']=4
    if case=='unsupported':q['filters']=dict(paint_seeds=[3])
    if case=='wrong_band':q['filters']=dict(float_min=.01,float_max=.03)
    if case=='all_opaque':
        for r in page:r['by']='symbol-ZZ%05d'%r['id']
    if case=='two_orders':page.append(dict(q,id=900,price=30000))
    if case=='shared_products':page[0]['by']=q['by']
    if case=='partial_fill':q['filled']=2
    if second:
        if case=='spelling':q['by']=q['by'].lower()
        if case=='allow_change':q['allow_trade_locked']=True
        if case=='partial_fill':q['filled']=3
        if case=='changed':q['by']='symbol-ZZ356X'
        if case=='new_order':q['id']=701
        if case=='quantity':q['filled']=4
        if case=='terms':q['filters']=dict(float_min=.18,float_max=.22)
        if case=='price_only':q['price']=12000
        if case=='second_clock':page.stamp=None

def run(t,p,case):
    original=t.feed324.Feed.call
    advance=t.s.advance
    record={}
    counts=[0]*4
    def capture(*args):
        track=advance(*args)
        if track:record.update(track.report)
        return track
    def call(feed,key,stage,params):
        page=original(feed,key,stage,params)
        n,ms=divmod(page.stamp[0]-t.T,60000)
        if params.get('name')==list(t.w.NAMES):
            if params.get('own'):
                if case=='own':page.append(t.bids()[19])
            else:
                counts[n]+=1
                mutate(t,case,n,counts[n]==2,page)
        return page
    original_mid=t.follow325.Feed.midpoint
    def midpoint(feed,*args):
        bridge=original_mid(feed,*args)
        if case=='mid_rise' and bridge['rows']:
            bridge['rows'][-1]['mills']+=1
        return bridge
    with patch.object(t.feed324.Feed,'call',call),patch.object(t.s,'advance',capture),patch.object(t.follow325.Feed,'midpoint',midpoint):
        result=p.run(t,{'mid_missing':'silent_B'}.get(case,'stable'))
    assert all(x not in json.dumps(record) for x in ('symbol-ZZ','order-0000000','abcdef12','99717182732'))
    assert record['actual_ev_usd'] is None and not record['execution_verified'] and record['confirmed_furnaces']==0
    return dict(state=result['state'],strict_depth=record.get('closest_depth',{}).get('accounts'),
        strict_first=result['fixed'],public_reads=counts,strict_stress=result['mid_stress'],
        checks=record.get('format_checks',[]),last_raw=record.get('last_depth',{}).get('raw',[{}])[-1])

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
        for k in ('state','strict_depth','strict_first','strict_stress'):
            assert a[case][k]==b[case][k],(case,k)
    assert b['opaque']['checks'][0]['status']=='format_review_only'
    assert b['opaque']['checks']==b['order_pseudonym']['checks']
    assert b['opaque']['strict_first'] is None and not b['null']['checks']
    print(json.dumps(dict(synthetic_only=True,new_real_samples=0,cases=len(CASES),before=a,after=b),indent=2))
if __name__=='__worker__':
    import test_wax as t,bridge_probe as p
    print(json.dumps({case:run(t,p,case) for case in CASES}))
elif __name__=='__main__': compare(sys.argv[1])
