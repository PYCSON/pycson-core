"""Generated tapes only. Exercise the real transport parser, storage and replay.
The only intervention is the order rows visible at each simulated response.
"""
from pathlib import Path
from unittest.mock import patch
import json,subprocess,sys
CASES=('low','jump','edge23_3','edge23_4','edge28_2','edge28_3','fee_split','tie',
       'anonymous_high','conditional_high','duplicate_high','unfunded','inverted','C_only','unseen','short_page')

def book(t,case,n,mode):
    rows=t.bids()[:20]
    for r in rows:r['price']+=4000
    q=rows.pop()
    cutoff={'edge23_3':23300,'edge23_4':23400,'edge28_2':28200,
            'edge28_3':28300,'fee_split':25000,'tie':28000}.get(case,22000)
    if case=='C_only' and n!=2:cutoff=39000
    count=81
    if case in ('anonymous_high','conditional_high','duplicate_high'):
        extra=dict(q,price=39000,id=500,by=t.uid(500))
        if case=='anonymous_high':extra['by']=None
        if case=='conditional_high':extra['filters']=dict(paint_seeds=[123])
        if case=='duplicate_high':extra['by']=t.uid(34)
        rows.append(extra)
        count-=1
    if case=='short_page':count=79
    rows.extend(dict(rows[0],id=j+1000,by=t.uid(j+1000),price=cutoff) for j in range(count))
    # At a tie the older orders (already appended) are ahead of q.
    q['price']=cutoff if case.startswith('edge') or case=='tie' else cutoff-100
    if case in ('jump','C_only') and mode in ('subset','inner_repeat'):q['price']=39000
    if case=='unfunded':q['filled']=q['amount']
    if case!='unseen':rows.append(q)
    rows.sort(key=lambda r:-r['price'])
    if case=='inverted' and mode=='outer':rows[0],rows[99]=rows[99],rows[0]
    return rows

def run(t,p,b,case):
    state={}
    advance=t.s.advance
    def record(*args):
        track=advance(*args)
        if track:state.update(track.report)
        return track
    with patch.object(b,'book',book),patch.object(t.s,'advance',record):
        d=b.run(t,p,case)
    assert state['actual_ev_usd'] is None and not state['execution_verified'] and not state['substitutions']
    return dict(fixed=d['fixed'],status=d['state'],bracket=d['bracket'],calls=d['focus_calls'],
                single=d['mid_stress'],pressure=d['stress234'],primary_caps=state.get('locked_cap_history',[]),
                last_cap=state.get('last_cap'),last_rejected=state.get('last_fourth_rejection'),exclusion=state.get('exclusion'))

def compare(old):
    here=Path(__file__).resolve()
    code="""import sys,runpy
from pathlib import Path
sys.path.insert(0,sys.argv[1])
import test_wax,bridge_probe,bracket_probe
assert Path(test_wax.__file__).resolve().parent==Path(sys.argv[1])
runpy.run_path(sys.argv[2],run_name='__worker__')
"""
    def execute(base):
        return json.loads(subprocess.check_output([sys.executable,'-I','-B','-c',code,str(base),str(here)]))
    a,b=execute(Path(old).resolve()),execute(here.parent)
    for c in CASES:
        assert all(a[c][k]==b[c][k] for k in ('fixed','calls','bracket','pressure','status','single')),c
    assert b['jump']['bracket']['stress'] and b['jump']['primary_caps'][0]['fourth_excluded_both']
    assert b['edge23_3']['last_cap']['fourth_excluded_both'] and not b['edge23_4']['last_cap']['fourth_excluded_both']
    print(json.dumps(dict(synthetic_only=True,new_real_samples=0,cases=len(CASES),before=a,after=b),indent=2))
if __name__=='__worker__':
    import test_wax as t,bridge_probe as p,bracket_probe as b
    print(json.dumps({case:run(t,p,b,case) for case in CASES}))
elif __name__=='__main__':compare(sys.argv[1])
