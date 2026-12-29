"""Synthetic six-read experiment, old/new desktop in independent processes."""
from pathlib import Path
import json,sys,subprocess
from unittest.mock import patch
CASES=('steady','edge_below','edge_above','rotate','same_owner','reserve','owner_backup','changed_condition','new_permission',
       'depleted','reduced','tie','rank_move','recovers','drop_c','bad_mid','lack','different_owner',
       'only_at_second','same_buyer_two','same_price_fifth','truncated')
def market(t,case,n,second,rows):
    # Before user exclusion and eligibility. Stable sort by price, ties retain page order.
    q=next(r for r in rows if r['id']==35)
    def extra(uid=51,price=16000,oid=501):
        rows.append(dict(q,by=t.uid(uid),price=price,id=oid))
    if case=='reserve':extra()
    if case in ('edge_below','edge_above'):extra(price=28200 if case=='edge_below' else 28300)
    if case=='owner_backup':extra(35)
    if case=='same_buyer_two':extra(34)
    if case in ('tie','same_price_fifth'):extra(price=39000)
    if case=='rank_move':extra(price=38500)
    if case=='depleted':extra(price=18000)
    if case=='truncated':
        for j in range(80):extra(34,15000,1001+j)
    if case=='reduced':q.update(amount=6,filled=3+int(n>=2)+int(n==3 and second))
    if case=='rank_move' and n>=2:q['price']=37000
    if case=='drop_c' and n==2:q['price']=16000
    if case=='depleted' and n==2 and second:q['filled']=4
    if n==2 and case in ('edge_below','edge_above','rotate','reserve','owner_backup','same_owner','same_buyer_two','truncated'):
        q.update(id=601,by=t.uid(35 if case in ('owner_backup','same_owner') else 61))
    if n==2 and case=='changed_condition':q['filters']=dict(float_min=.18,float_max=.23)
    if n==2 and case=='new_permission':q['allow_trade_locked']=True
    if n==2 and case=='different_owner':q['by']=t.uid(61)
    if n==2 and case=='lack' and second:rows.remove(q)
    if n==3 and case in ('rotate','edge_below','edge_above'):q.update(id=602,by=t.uid(62))
    if n==2 and case=='recovers':q.update(id=601,by=t.uid(61))
    if n==2 and case=='only_at_second' and second:rows.remove(q)
    if case=='only_at_second':extra(price=38000)
    if n==1 and second and case in ('tie','same_price_fifth'):
        rows.remove(q if case=='tie' else rows[-1])
    rows.sort(key=lambda r:-r['price'])
    return rows

def run(t,p,case):
    original=t.feed324.Feed.call
    advance=t.s.advance
    record={}
    def capture(*a):
        state=advance(*a)
        if state:record.update(state.report)
        return state
    def call(feed,key,stage,params):
        page=original(feed,key,stage,params)
        if params['skip'] and not params.get('own'):page.clear()
        if not params.get('own') and params['skip']==0 and params['name']==list(t.w.NAMES):
            n,ms=divmod(page.stamp[0]-t.T,60000)
            market(t,case,n,ms>10000,page)
        return page
    with patch.object(t.feed324.Feed,'call',call),patch.object(t.s,'advance',capture):
        result=p.run(t,'silent_C' if case=='bad_mid' else case)
    assert 'abcdef12-' not in json.dumps(record) and record['substitutions']==0
    steps=record['steps']
    result.update(six=record.get('six_read_depth'),cohort=record.get('same_order_stress_chain'),
        observations=[dict(round=s['round'],depth=x['accounts'],owners=x['owner_only_depth'],
            fourth_product=x['by_product'][3],truncated=x['full_head_seen'],
            stress234=x['no_app']['stress234'] if x['no_app'] else None)
            for s in steps if (x:=s.get('seats'))])
    return result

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
    for c in CASES:
        assert a[c]['fixed']==b[c]['fixed'] and a[c]['calls_C']==b[c]['calls_C'],c
        assert a[c]['mid_stress']==b[c]['mid_stress'],c
    assert a['reserve']['mid_stress'] and b['reserve']['cohort'] is False
    assert b['rotate']['six']==[5,5,5,4] and b['rotate']['cohort'] is None
    assert not b['edge_below']['cohort'] and b['edge_above']['cohort']
    assert b['steady']['cohort'] and b['tie']['cohort'] and b['reduced']['cohort']
    print(json.dumps(dict(synthetic_only=True,new_real_samples=0,cases=len(CASES),before=a,after=b),indent=2))
if __name__=='__worker__':
    import test_wax as t,bridge_probe as p
    print(json.dumps({case:run(t,p,case) for case in CASES}))
elif __name__=='__main__':compare(sys.argv[1])
